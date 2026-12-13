"""Shared SQL read policy for document retrieval queries."""

READ_PERMISSION_SQL = """
d.tenant_id = %(tenant_id)s
AND (
    d.owner_id = %(user_id)s
    OR EXISTS (
        SELECT 1 FROM document_grants AS g
        WHERE g.document_id = d.id
          AND g.grant_type = 'user'
          AND g.grantee = %(user_id)s
    )
    OR EXISTS (
        SELECT 1 FROM document_grants AS g
        WHERE g.document_id = d.id
          AND g.grant_type = 'role'
          AND g.grantee = ANY(%(roles)s::text[])
    )
)
"""
