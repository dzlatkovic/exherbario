// Curation › Accounts: create accounts with roles, change roles, deactivate or reactivate accounts, delete unused ones.
import {bindForm, confirmAction, endpoint, find, request, status} from "./core.js";

function chosenRoles(data) {
  const roles = data.getAll("roles");
  if (!roles.length) throw new Error("Choose at least one role.");
  return roles;
}

bindForm("new-account", async (data) => {
  await request("/api/users/add-new-user", {method: "POST", json: {
    name: data.get("name").trim(), surname: data.get("surname").trim(), email: data.get("email").trim(),
    password: data.get("password"), roles: chosenRoles(data)}});
  window.location.reload();
  return "Account created.";
});

for (const row of find("accounts").querySelectorAll("li[data-user]")) {
  const message = row.querySelector(":scope > .feedback");
  const user = endpoint(row.dataset.user);
  const roleForm = row.querySelector(".role-form");
  if (roleForm) {
    bindForm(roleForm, async (data) => {
      await request(`/api/users/${user}/roles`, {method: "PUT", json: {roles: chosenRoles(data)}});
      window.location.reload();
      return "Roles saved.";
    });
  }
  row.querySelector("[data-active]")?.addEventListener("click", async (event) => {
    const active = event.currentTarget.dataset.active === "true";
    try {
      await request(`/api/users/update/is_active?user_id=${user}&is_active=${active}`, {method: "PUT"});
      window.location.reload();
    } catch (error) {
      status(message, error.message, true);
    }
  });
  row.querySelector("[data-delete]")?.addEventListener("click", async () => {
    if (!await confirmAction(`Delete ${row.dataset.name}?`,
      "Only accounts that never recorded anything can be deleted. Otherwise deactivate the account instead.", "Delete")) return;
    try {
      await request(`/api/users/delete-user?user_id=${user}`, {method: "DELETE"});
      row.remove();
    } catch (error) {
      status(message, error.message, true);
    }
  });
}
