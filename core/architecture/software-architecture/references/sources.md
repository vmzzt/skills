# Sources: software-architecture

- Alistair Cockburn, "Hexagonal Architecture" (ports and adapters), 2005.
  https://alistair.cockburn.us/hexagonal-architecture/ . Ports, adapters, driving and driven sides,
  testing the application without UI or database.
- Robert C. Martin, *Clean Architecture*, Prentice Hall, 2017. The dependency rule, concentric
  layers, boundaries, "the database is a detail".
- Eric Evans, *Domain-Driven Design: Tackling Complexity in the Heart of Software*, Addison-Wesley,
  2003. Ubiquitous language, bounded context, context map relations (part IV), aggregates,
  anticorruption layer.
- Vaughn Vernon, *Implementing Domain-Driven Design*, Addison-Wesley, 2013. Aggregate design rules:
  small aggregates, reference by id, eventual consistency between aggregates.
- David L. Parnas, "On the Criteria To Be Used in Decomposing Systems into Modules", Communications
  of the ACM 15(12), 1972. Information hiding as the criterion for module boundaries.
- Melvin E. Conway, "How Do Committees Invent?", Datamation, 1968. System structure mirrors the
  communication structure of the organization (team ownership as a force).
- Martin Fowler, "MonolithFirst", 2015. https://martinfowler.com/bliki/MonolithFirst.html .
  Start with a monolith; split when boundaries are understood.
- Neal Ford, Rebecca Parsons, Patrick Kua, *Building Evolutionary Architectures*, O'Reilly, 2017
  (2nd ed. 2023). Architectural fitness functions: an automated check per decision.
- Len Bass, Paul Clements, Rick Kazman, *Software Architecture in Practice*, 4th ed., Addison-Wesley,
  2021. Quality attributes as the forces that drive architecture decisions.
- Michael Nygard, "Documenting Architecture Decisions", 2011.
  https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions . Origin of ADRs (written
  by `decision-record`).
- Adam Tornhill, *Software Design X-Rays*, Pragmatic Bookshelf, 2018. Change coupling from version
  control history as evidence for boundaries (basis of `scripts/change_coupling.sh`).

Internal: module rules are enforced by step 6 of this skill and the dependency linter of `references/tools.md` (principle 7 of
`PRINCIPLES.md`: architecture forced at the root, checked in the gate).
