"""
The two products this team works on in the TRSC project, and the JIRA
components that identify each one. Single source of truth for skills that
scope by product (/releasenotes, /fetchstaging) or apply product-specific
conventions (/analyse, /draft, /create).

Edit PRODUCTS to add, change, or remove components — no other code changes
needed. Bistro Connect is the main product: any issue without an ALP IL
component counts as Bistro Connect.
"""

PRODUCTS = {
    "Bistro Connect": ["Service center"],  # same as DEFAULT_COMPONENT in jira_client.py
    "ALP IL": ["ALP IL - Administration", "ALP IL - Operation", "ALP IL - Reservation"],
}
DEFAULT_PRODUCT = "Bistro Connect"

_LOOKUP = {name.casefold(): name for name in PRODUCTS}


def components_for(product: str) -> list:
    """Components of a product, matched case-insensitively, e.g. components_for('alp il')."""
    name = _LOOKUP.get(product.strip().casefold())
    if not name:
        raise ValueError(f"Unknown product '{product}'. Known: {list(PRODUCTS)}")
    return list(PRODUCTS[name])


def product_of(issue) -> str:
    """Product an issue belongs to, from its components; DEFAULT_PRODUCT when none match."""
    names = {c.name for c in (issue.fields.components or [])}
    for product, components in PRODUCTS.items():
        if product != DEFAULT_PRODUCT and names & set(components):
            return product
    return DEFAULT_PRODUCT


def component_clause(product: str, exclude: bool = False) -> str:
    """JQL clause scoping to a product's components, or excluding them with exclude=True.
    e.g. component_clause('ALP IL', exclude=True) ->
    'component not in ("ALP IL - Administration", "ALP IL - Operation", "ALP IL - Reservation")'
    """
    quoted = ", ".join(f'"{c}"' for c in components_for(product))
    return f"component {'not in' if exclude else 'in'} ({quoted})"
