"""Roles: researcher, curator, reviewer (senior researcher) and admin, each checked where it matters."""

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from app.chemistry.tests.integration_tests.test_sample_vouchers import (BASE, headers_for, release_voucher,
                                                                        sample_payload, vouchers)
from app.config import settings
from app.tests import TestClass, client
from app.tests.test_session import browser, sign_in
from app.users.services import UserServices

EXTRACT = {"batch_code": "MeOH-1", "kind": "extract", "method_reference": "Maceration in methanol, 3 × 24 h",
           "plant_material_mass_g": 50}


def account(email, *roles):
    return UserServices.create_user("Test", email.split("@")[0], email, "password", roles)


class TestRoles(TestClass):
    def people(self):
        users = {
            "researcher": account("researcher@example.org", "researcher"),
            "curator": account("curator@example.org", "curator"),
            "reviewer": account("reviewer@example.org", "reviewer"),
            "admin": account("admin@example.org", "admin"),
        }
        return users, {name: headers_for(user) for name, user in users.items()}

    def test_each_role_reaches_only_its_own_actions(self):
        _, headers = self.people()
        (voucher,), _ = vouchers(1)
        checks = {
            # action: roles allowed
            "release voucher": (lambda h: client.put(f"/api/specimen/{voucher}/visibility", headers=h,
                                                     json={"is_public": True, "public_location": "region"}),
                                {"curator"}),
            "create study": (lambda h: client.post(f"{BASE}/studies", headers=h, json={"title": "Study"}),
                             {"researcher", "reviewer"}),
            "review queue": (lambda h: client.get("/api/depositions/review", headers=h), {"reviewer"}),
            "list accounts": (lambda h: client.get("/api/users/get-all-users", headers=h), {"admin"}),
        }
        for action, (call, allowed) in checks.items():
            for role, header in headers.items():
                status = call(header).status_code
                assert (status < 400) == (role in allowed), f"{role} → {action}: {status}"

    def test_reviewer_includes_researcher(self):
        users, _ = self.people()
        assert users["reviewer"].roles == ("researcher", "reviewer")
        assert users["reviewer"].granted == ("reviewer",)

    def test_role_changes_apply_to_existing_sessions(self):
        users, headers = self.people()
        (voucher,), _ = vouchers(1)
        release = lambda: client.put(f"/api/specimen/{voucher}/visibility", headers=headers["researcher"],
                                     json={"is_public": True, "public_location": "region"})
        assert release().status_code == 403
        granted = client.put(f"/api/users/{users['researcher'].user_id}/roles", headers=headers["admin"],
                             json={"roles": ["researcher", "curator"]})
        assert granted.status_code == 200, granted.text
        assert granted.json()["granted"] == ["researcher", "curator"]
        assert release().status_code == 200
        me = client.get("/api/users/me", headers=headers["researcher"]).json()
        assert me["roles"] == ["researcher", "curator"] and me["role_labels"] == ["Researcher", "Curator"]

    def test_role_changes_are_validated(self):
        users, headers = self.people()
        path = f"/api/users/{users['researcher'].user_id}/roles"
        assert client.put(path, headers=headers["admin"], json={"roles": []}).status_code == 422
        assert client.put(path, headers=headers["admin"], json={"roles": ["superuser"]}).status_code == 422
        assert client.put(path, headers=headers["curator"], json={"roles": ["admin"]}).status_code == 403
        own = client.put(f"/api/users/{users['admin'].user_id}/roles", headers=headers["admin"],
                         json={"roles": ["researcher"]})
        assert own.status_code == 422 and "your own administrator role" in own.json()["detail"]
        # Another administrator may remove it, as long as one active administrator remains.
        second = account("second@example.org", "admin")
        assert client.put(f"/api/users/{users['admin'].user_id}/roles", headers=headers_for(second),
                          json={"roles": ["researcher"]}).status_code == 200

    def test_new_accounts_get_the_chosen_roles(self):
        _, headers = self.people()
        created = client.post("/api/users/add-new-user", headers=headers["admin"], json={
            "name": "New", "surname": "Person", "email": "new@example.org", "password": "password",
            "roles": ["curator", "reviewer"]})
        assert created.status_code == 200, created.text
        assert created.json()["granted"] == ["curator", "reviewer"]
        assert created.json()["roles"] == ["researcher", "curator", "reviewer"]
        default = client.post("/api/users/add-new-user", headers=headers["admin"], json={
            "name": "Other", "surname": "Person", "email": "other@example.org", "password": "password"})
        assert default.json()["granted"] == ["researcher"]
        unknown = client.post("/api/users/add-new-user", headers=headers["admin"], json={
            "name": "Bad", "surname": "Role", "email": "bad@example.org", "password": "password", "roles": ["owner"]})
        assert unknown.status_code == 422

    def test_curation_tabs_follow_roles(self):
        self.people()
        pages = {}
        for role in ("researcher", "curator", "reviewer", "admin"):
            web = browser()
            assert sign_in(web, f"{role}@example.org").status_code == 303
            pages[role] = web
        assert pages["researcher"].get("/curation").status_code == 404
        assert "/curation" not in pages["researcher"].get("/researcher").text.split("<main", 1)[0]
        to_vouchers = pages["curator"].get("/curation", follow_redirects=False)
        assert to_vouchers.status_code == 303 and to_vouchers.headers["location"] == "/curation/vouchers"
        assert pages["curator"].get("/curation/accounts").status_code == 404
        accounts = pages["admin"].get("/curation/accounts")
        assert accounts.status_code == 200 and "Senior researcher" in accounts.text
        review = pages["reviewer"].get("/curation")
        assert review.status_code == 200 and 'href="/curation/vouchers"' not in review.text
        assert "Senior researcher" in review.text  # the account menu names the roles

    def deposit(self, owner, curator, reviewer, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(settings, "PUBLIC_BASE_URL", "https://herbar.example.edu")
        (voucher,), _ = vouchers(1)
        assert client.post("/api/institutions", headers=reviewer, json={"code": "EXU", "name": "Example"}).status_code == 201
        study = client.post(f"{BASE}/studies", headers=owner, json={"title": "Extracts"}).json()["id"]
        sample = client.post(f"{BASE}/studies/{study}/samples", headers=owner,
                             json=sample_payload([(voucher, "sampled_from_voucher")])).json()["id"]
        preparation = client.post(f"{BASE}/samples/{sample}/preparations", headers=owner, json=EXTRACT).json()["id"]
        created = client.post("/api/depositions", headers=owner, json={
            "institution": "EXU", "title": "Extracts", "license": "CC BY 4.0",
            "contributors": [{"name": "F. Scientist", "role": "analyst"}], "preparation_ids": [preparation]})
        assert created.status_code == 201, created.text
        path = f"/api/depositions/{created.json()['id']}"
        refused = client.get(f"{path}/draft/preview", headers=owner)
        assert refused.status_code == 409 and "A curator must release these vouchers" in refused.json()["detail"]
        # Releasing the voucher is the curator's, not the senior researcher's.
        assert client.put(f"/api/specimen/{voucher}/visibility", headers=reviewer,
                          json={"is_public": True, "public_location": "region"}).status_code == 403
        release_voucher(curator, voucher)
        preview = client.get(f"{path}/draft/preview", headers=owner).json()
        return path, {key: preview[key] for key in ("draft_revision", "snapshot_sha256", "releases_sha256")}

    def test_senior_researcher_publishes_their_own_deposition(self, monkeypatch, tmp_path):
        _, headers = self.people()
        path, approval = self.deposit(headers["reviewer"], headers["curator"], headers["reviewer"], monkeypatch, tmp_path)
        published = client.post(f"{path}/publish", headers=headers["reviewer"], json=approval)
        assert published.status_code == 200, published.text

    @pytest.mark.parametrize("publisher", ["researcher", "curator", "admin"])
    def test_only_senior_researchers_publish(self, publisher, monkeypatch, tmp_path):
        _, headers = self.people()
        path, approval = self.deposit(headers["researcher"], headers["curator"], headers["reviewer"],
                                      monkeypatch, tmp_path)
        assert client.post(f"{path}/submission", headers=headers["researcher"]).status_code == 200
        assert client.post(f"{path}/publish", headers=headers[publisher], json=approval).status_code == 403
        assert client.post(f"{path}/publish", headers=headers["reviewer"], json=approval).status_code == 200

    def test_senior_researchers_read_but_do_not_change_other_studies(self):
        _, headers = self.people()
        owner = headers["researcher"]
        (voucher,), _ = vouchers(1)
        study = client.post(f"{BASE}/studies", headers=owner, json={"title": "Private study"}).json()["id"]
        assert client.get(f"{BASE}/studies/{study}", headers=headers["reviewer"]).status_code == 200
        sample = sample_payload([(voucher, "sampled_from_voucher")])
        assert client.post(f"{BASE}/studies/{study}/samples", headers=headers["reviewer"], json=sample).status_code == 404
        assert client.post(f"{BASE}/studies/{study}/samples", headers=owner, json=sample).status_code == 201
        counts = {"samples": 0, "preparations": 0, "runs": 0, "imports": 0}
        assert client.delete(f"{BASE}/studies/{study}", headers=headers["reviewer"], params=counts).status_code == 404
        assert client.get(f"{BASE}/studies/{study}", headers=owner).status_code == 200

    def test_removing_the_researcher_role_closes_own_studies(self):
        users, headers = self.people()
        study = client.post(f"{BASE}/studies", headers=headers["researcher"], json={"title": "Mine"}).json()["id"]
        assert client.put(f"/api/users/{users['researcher'].user_id}/roles", headers=headers["admin"],
                          json={"roles": ["curator"]}).status_code == 200
        web = browser()
        assert sign_in(web, "researcher@example.org").status_code == 303
        assert web.get(f"/researcher/studies/{study}").status_code == 404

    def test_senior_researchers_do_not_change_other_drafts(self):
        _, headers = self.people()
        assert client.post("/api/institutions", headers=headers["reviewer"],
                           json={"code": "EXU", "name": "Example"}).status_code == 201
        created = client.post("/api/depositions", headers=headers["researcher"], json={
            "institution": "EXU", "title": "Draft", "license": "CC BY 4.0"}).json()
        path = f"/api/depositions/{created['id']}"
        opened = client.get(f"{path}/draft", headers=headers["reviewer"])
        assert opened.status_code == 200 and opened.json()["owned"] is False
        assert client.get(f"{path}/draft", headers=headers["researcher"]).json()["owned"] is True
        assert client.put(f"{path}/draft", headers=headers["reviewer"], json={
            "title": "Changed", "expected_revision": created["draft_revision"]}).status_code == 404
        assert client.delete(f"{path}/draft", headers=headers["reviewer"],
                             params={"expected_revision": created["draft_revision"]}).status_code == 404

    def test_the_last_administrator_cannot_be_deactivated_or_deleted(self):
        users, headers = self.people()
        second = account("second@example.org", "admin")
        assert client.put("/api/users/update/is_active", headers=headers_for(second),
                          params={"user_id": users["admin"].user_id, "is_active": False}).status_code == 200
        # Only `second` is left: deactivating it would leave no administrator, whoever asks.
        with pytest.raises(ValueError, match="At least one active administrator"):
            UserServices.update_user_is_active(second.user_id, False)
        with pytest.raises(ValueError, match="At least one active administrator"):
            UserServices.delete_user_by_id(second.user_id)
        with pytest.raises(ValueError, match="At least one active administrator"):
            UserServices.update_user_roles(second.user_id, ["researcher"], users["admin"].user_id)

    def test_my_work_hides_studies_and_drafts_without_the_researcher_role(self):
        users, headers = self.people()
        client.post(f"{BASE}/studies", headers=headers["researcher"], json={"title": "Secret study title"})
        assert client.post("/api/institutions", headers=headers["reviewer"],
                           json={"code": "EXU", "name": "Example"}).status_code == 201
        draft = client.post("/api/depositions", headers=headers["researcher"],
                            json={"institution": "EXU", "title": "Secret draft title"}).json()
        assert client.put(f"/api/users/{users['researcher'].user_id}/roles", headers=headers["admin"],
                          json={"roles": ["curator"]}).status_code == 200
        web = browser()
        assert sign_in(web, "researcher@example.org").status_code == 303
        page = web.get("/researcher").text
        assert "Secret study title" not in page and "Secret draft title" not in page
        assert "need the researcher role" in page
        assert web.get("/researcher/depositions/new").status_code == 404
        assert web.get(f"/researcher/depositions/{draft['id']}").status_code == 404

    def test_directories_offer_only_what_the_role_can_save(self):
        self.people()
        pages = {}
        for role in ("curator", "reviewer", "admin"):
            pages[role] = browser()
            assert sign_in(pages[role], f"{role}@example.org").status_code == 303
        admin = pages["admin"].get("/curation/directories")
        assert admin.status_code == 200 and 'data-kind="institutions"' in admin.text
        assert 'href="/curation/directories/storage"' not in admin.text
        assert pages["admin"].get("/curation/directories/storage").status_code == 404
        curator = pages["curator"].get("/curation/directories")
        assert 'data-kind="storage"' in curator.text and "/curation/directories/institutions" not in curator.text
        reviewer = pages["reviewer"].get("/curation/directories/bibliography")
        assert reviewer.status_code == 200 and "/curation/directories/taxonomy" not in reviewer.text


def test_downgrade_gives_superuser_only_to_accounts_with_every_role(tmp_path):
    database = tmp_path / "roles.db"
    project = Path(__file__).resolve().parents[2]
    env = {**__import__("os").environ, "DATABASE_URL": f"sqlite:///{database}"}

    def alembic(*args):
        subprocess.run([sys.executable, "-m", "alembic", *args], cwd=project, env=env, check=True, timeout=60)

    alembic("upgrade", "head")
    with sqlite3.connect(database) as db:
        db.executemany("INSERT INTO users (user_id, email, is_active, roles) VALUES (?, ?, 1, ?)", [
            ("all", "all@example.org", "researcher,curator,reviewer,admin"),
            ("admin", "admin@example.org", "admin"),
            ("curator", "curator@example.org", "curator"),
            ("senior", "senior@example.org", "reviewer"),
            ("lab", "lab@example.org", "researcher,curator"),
        ])
    alembic("downgrade", "0020")
    with sqlite3.connect(database) as db:
        rows = {user_id: (superuser, active) for user_id, superuser, active
                in db.execute("SELECT user_id, is_superuser, is_active FROM users")}
    # Only every role makes a superuser; accounts without researcher access are deactivated, not made researchers.
    assert rows == {"all": (1, 1), "admin": (0, 0), "curator": (0, 0), "senior": (0, 1), "lab": (0, 1)}
