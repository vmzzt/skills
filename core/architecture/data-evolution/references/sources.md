# Sources: data-evolution

- Scott W. Ambler, Pramod J. Sadalage, *Refactoring Databases: Evolutionary Database Design*,
  Addison-Wesley, 2006. Transition period, expand and contract of schema, data migration as a
  refactoring with tests.
- Danilo Sato, "ParallelChange", martinfowler.com, 2014. https://martinfowler.com/bliki/ParallelChange.html .
  Expand, migrate, contract.
- Pramod Sadalage, Martin Fowler, "Evolutionary Database Design", martinfowler.com, 2016.
  https://martinfowler.com/articles/evodb.html . Migrations versioned with code, every change tested.
- PostgreSQL documentation, "CREATE INDEX" (Building Indexes Concurrently) and "ALTER TABLE" (lock
  levels, NOT VALID constraints). https://www.postgresql.org/docs/current/sql-createindex.html ,
  https://www.postgresql.org/docs/current/sql-altertable.html , explicit locking:
  https://www.postgresql.org/docs/current/explicit-locking.html .
- MySQL 8.0 Reference Manual, "Online DDL Operations".
  https://dev.mysql.com/doc/refman/8.0/en/innodb-online-ddl-operations.html .
- GitHub, gh-ost (triggerless online schema migration for MySQL). https://github.com/github/gh-ost .
- Martin Kleppmann, *Designing Data-Intensive Applications*, O'Reilly, 2017, ch. 4 (encoding and
  evolution: backward and forward compatibility while old and new code coexist).
- Brazil, Lei 13.709/2018 (LGPD), arts. 5, 6 (purpose, necessity), 11 (sensitive data), 46 (security
  measures). https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm .
- EU Regulation 2016/679 (GDPR), art. 5 (minimization, storage limitation), art. 17 (erasure),
  art. 25 (data protection by design), art. 32 (security of processing).
- OWASP Password Storage Cheat Sheet.
  https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html .

Field lessons, kept as principles: prove an upgrade on a volume or database created by the
OLD version, not a clean one; backup never becomes a table visible to the application; destructive
commands run isolated, with the target checked and a human OK.
