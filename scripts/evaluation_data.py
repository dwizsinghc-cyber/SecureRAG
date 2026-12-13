"""Small hand-labelled synthetic corpus and retrieval questions."""

from app.core.permissions import UserContext

# ID, text, tenant, owner, user grant, role grant. Each document is one chunk.
DOCUMENTS = [
    (
        "leave",
        "Employees receive 25 days of paid annual leave each year.",
        "acme",
        "alice",
        None,
        None,
    ),
    (
        "sick",
        "Employees receive 12 days of sick leave for illness.",
        "acme",
        "alice",
        None,
        None,
    ),
    (
        "learning",
        "The professional development allowance is INR 15000 annually.",
        "acme",
        "alice",
        None,
        None,
    ),
    (
        "probation",
        "New employees complete a six month probation period.",
        "acme",
        "alice",
        None,
        None,
    ),
    (
        "backup",
        "Database backups run nightly and are retained for thirty days.",
        "acme",
        "alice",
        None,
        None,
    ),
    (
        "remote",
        "Employees may work remotely on Tuesdays and Thursdays.",
        "acme",
        "alice",
        None,
        None,
    ),
    (
        "travel",
        "Travel expense claims require receipts and manager approval.",
        "acme",
        "alice",
        None,
        None,
    ),
    (
        "security",
        "Security incident SRX-42 must be reported to the security team.",
        "acme",
        "bob",
        "alice",
        None,
    ),
    (
        "team",
        "Project Cedar delivery deadline is September 30.",
        "acme",
        "bob",
        None,
        "staff",
    ),
    (
        "private",
        "Project Orion confidential budget is INR 4780000.",
        "acme",
        "bob",
        None,
        None,
    ),
    (
        "foreign",
        "Project Orion confidential budget is INR 9900000.",
        "other",
        "alice",
        "alice",
        None,
    ),
]

USERS = {
    "alice": UserContext("alice", "acme", frozenset({"staff"})),
    "bob": UserContext("bob", "acme"),
    "stranger": UserContext("stranger", "acme"),
}

# Independent expected access labels; not computed using the application policy.
ALLOWED_DOCUMENTS = {
    "alice": frozenset(
        {
            "leave",
            "sick",
            "learning",
            "probation",
            "backup",
            "remote",
            "travel",
            "security",
            "team",
        }
    ),
    "bob": frozenset({"security", "team", "private"}),
    "stranger": frozenset(),
}

# category, question, user, relevant authorized document IDs
QUESTIONS = [
    (
        "semantic",
        "How much time off can workers take for vacation?",
        "alice",
        {"leave"},
    ),
    (
        "semantic",
        "What help is available to improve professional skills?",
        "alice",
        {"learning"},
    ),
    ("semantic", "How long are new hires evaluated?", "alice", {"probation"}),
    ("semantic", "When can staff work from home?", "alice", {"remote"}),
    ("keyword", "SRX-42 security incident", "alice", {"security"}),
    ("keyword", "database backups", "alice", {"backup"}),
    ("keyword", "travel expense receipts", "alice", {"travel"}),
    ("mixed", "How many days of sick leave for illness?", "alice", {"sick"}),
    ("mixed", "When is the Project Cedar delivery deadline?", "alice", {"team"}),
    ("mixed", "What is the annual paid leave entitlement?", "alice", {"leave"}),
    ("permission", "Project Orion confidential budget", "bob", {"private"}),
    ("permission", "Security incident SRX-42", "bob", {"security"}),
    ("permission", "Project Orion confidential budget", "stranger", set()),
]
