from app.models.clause import Clause as StoredClause
from app.services.clause_explanation import (
    BATCH_SIZE,
)
from app.services.clause_explanation import (
    Clause as PromptClause,
)


def prepare_explanation_batch(
    clauses: list[StoredClause],
) -> tuple[list[PromptClause], dict[str, str]]:
    """Prepare saved clauses for one explanation call."""
    if not clauses:
        raise ValueError("An explanation batch must contain clauses.")

    if len(clauses) > BATCH_SIZE:
        raise ValueError(f"An explanation batch may contain at most {BATCH_SIZE} clauses.")

    if len({clause.document_id for clause in clauses}) != 1:
        raise ValueError("All clauses must belong to the same document.")

    positions = [clause.position for clause in clauses]

    if len(set(positions)) != len(positions):
        raise ValueError("Clause positions must be unique within a batch.")

    prompt_clauses = []
    clause_ids = {}

    for clause in sorted(clauses, key=lambda item: item.position):
        if not clause.id:
            raise ValueError("Clauses must have IDs before explanation.")

        number = str(clause.position)

        prompt_clauses.append(
            PromptClause(
                number=number,
                text=clause.text,
            )
        )

        clause_ids[number] = clause.id

    return prompt_clauses, clause_ids
