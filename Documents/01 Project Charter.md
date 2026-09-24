# 01 Project Charter Group 8 • Jurix

## Team Members

Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik

## Problem Statement

Today, many people do not have in-depth legal knowledge or know their rights when navigating everyday situations like housing disputes, workplace issues, or contracts they're asked to sign. Many professional tools like Westlaw and LexisNexis are built for practicing attorneys and government officials, making both pricing and accessibility out of reach for the common people. Our goal is to make law a more accessible domain while maintaining accuracy needed to navigate any legal troubles a user may have.

## Project Objectives

- Report past cases and laws relevant to the user’s current situation, scoped to their selected jurisdiction.
- Highlight important clauses in contracts (e.g. Terms and Conditions).
- Translate complex legal jargon for the average citizen.
- Let users save and organize research into ongoing matters.

## Stakeholders

| Role | Name | Responsibilities |
| --- | --- | --- |
| Project Coordinator | Rachit Kumar | Assigned TA who acts as product owner: approves work/features, adjusts sprint priorities and deadlines, and grades results. |
| Product Owner/Development Team | Shrey Agarwal, Khue Pham, Noah Pien, Rachel Rafik | Designs, builds, and tests the platform. |
| End Users | People who are navigating a legal situation or reviewing a contract with/without professional legal training | Provide feedback through testing and real-world usage. |

## Project Deliverables

### Descriptions of Major Services and Outputs

- Jurisdiction intake form (Country / State / Province / Federal + issue description).
- RAG research engine returning citation grounded case law and statute explanations.
- Evidence viewer with source excerpts and links.
- Contract/ToS clause highlighter with plain-language explanations.
- Matter board workspace for saving, tagging, and organizing research.
- User accounts with authentication.
- Persistent "research, not legal advice" disclaimers in UI and API responses.

### Platforms/Frameworks

**Frontend**

- Next.js + TypeScript
- Tailwind + shadcn/ui

**Backend**

- FastAPI (Python)

**Database**

- PostgreSQL + pgvector

**RAG**

- LlamaIndex
- Hybrid retrieval (vector + keyword)

**AI**

- Embeddings model
- Generator model
- Classifier model

**Data**

- CourtListener
- CAP
- U.S. Code
- govinfo

**Auth**

- Auth.js or Clerk

**Jobs**

- Celery + Redis