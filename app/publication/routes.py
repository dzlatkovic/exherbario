"""Publication Router module.

This module contains the API routers related to the Publication entity.
"""

from fastapi import APIRouter, Depends, Query

from app.publication.controller import PublicationController, PublicationAuthorsController
from app.publication.schemas import (
    PublicationSchema,
    PublicationSchemaIn,
    PublicationAuthorsSchema,
    PublicationAuthorsSchemaIn, PublicationSchemaUpdate
)
from app.users.controller import JWTBearer
from app.users.models import User

publication_router = APIRouter(prefix="/api/publication", tags=["Publication"])


@publication_router.get("/doi-lookup", dependencies=[Depends(JWTBearer("curator", "reviewer"))])
def lookup_doi(doi: str = Query(..., min_length=7, max_length=300)):
    """Propose bibliography fields for a DOI from Crossref, with `warnings` to check and the `source` to cite.
    `existing_pub_id` is set when the DOI is already in the bibliography. Nothing is saved: send the reviewed
    fields, with `source`, to `POST /create-new-publication`."""
    return PublicationController.lookup_doi(doi)


@publication_router.post("/create-new-publication", response_model=PublicationSchema)
def create_new_publication(publication: PublicationSchemaIn, actor: User = Depends(JWTBearer("curator", "reviewer"))):
    """Create a new publication record.
    :param publication: The publication information to create
    :type publication: PublicationSchemaIn
    :return: The created publication record
    :rtype: PublicationSchema
    """
    return PublicationController.create_new_publication(doi=publication.doi,
                                                        year=publication.year,
                                                        journal=publication.journal,
                                                        title=publication.title,
                                                        abstract=publication.abstract,
                                                        source=publication.source, actor_id=actor.user_id)


@publication_router.get("/get-all", dependencies=[Depends(JWTBearer())], response_model=list[PublicationSchema])
def get_all():
    """Get all publication records
    :return: A list of all publication records.
    :rtype: list[PublicationSchema]
    """
    return PublicationController.get_all()


@publication_router.get("/get-publication-by-id", dependencies=[Depends(JWTBearer())], response_model=PublicationSchema)
def get_publication_by_id(pub_id: str):
    """Get a publication record by ID
    :param pub_id: The ID of the publication record to retrieve
    :type pub_id: str
    :return: The publication record with the specified ID
    :rtype: PublicationSchema
    """
    return PublicationController.get_publication_by_id(pub_id)


@publication_router.delete("/delete-publication",
                           dependencies=[Depends(JWTBearer("curator", "reviewer"))])
def delete_publication_by_id(pub_id: str):
    """Delete a publication record by ID
    :param pub_id: The ID of the publication record to delete
    :type pub_id: str
    """
    return PublicationController.delete_publication_by_id(pub_id)


@publication_router.put("/update-publication", response_model=PublicationSchema,
                        dependencies=[Depends(JWTBearer("curator", "reviewer"))])
def update_publication(pub_id: str, publication: PublicationSchemaUpdate):
    """
    `Update a publication by id.`

    :param pub_id: The id of the publication you want to update
    :type pub_id: str
    :param publication: PublicationSchemaUpdate
    :type publication: PublicationSchemaUpdate
    :return: A publication object
    """
    return PublicationController.update_publication(pub_id, publication)


publication_authors_router = APIRouter(prefix="/api/publication_authors",
                                       tags=["Publication authors"])


@publication_authors_router.post("/create-new-publication-authors",
                                 response_model=PublicationAuthorsSchema,
                                 dependencies=[Depends(JWTBearer("curator", "reviewer"))])
def create_new_publication_authors(publication_authors: PublicationAuthorsSchemaIn):
    """Creates a new publication author mapping with the provided information

    :param publication_authors: The publication author information
    :type publication_authors: PublicationAuthorsSchemaIn
    :return: The created publication author record
    :rtype: PublicationAuthorsSchema
    """
    return PublicationAuthorsController.create_new_publication_authors(
        user_id=publication_authors.user_id,
        publication_id=publication_authors.publication_id
    )


@publication_authors_router.delete("/delete-publication-authors",
                                   dependencies=[Depends(JWTBearer("curator", "reviewer"))])
def delete_publication_authors_by_id(publication_authors_id: str):
    """Delete a publication author mapping by ID

    :param publication_authors_id: The ID of the publication author record to delete
    :type publication_authors_id: str
    """
    return PublicationAuthorsController.delete_publication_authors_by_id(publication_authors_id)


@publication_authors_router.get("/get-publication-report", dependencies=[Depends(JWTBearer())])
def get_publication_report():
    """
    This function returns a dictionary containing
    the publication doi number, the authors,
    and plant species used in the published study
    :return: A list of dictionaries.
    """
    return PublicationAuthorsController.get_publication_report()
