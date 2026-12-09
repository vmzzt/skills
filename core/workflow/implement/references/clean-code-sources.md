# Sources: clean-code

Primary sources only. Each line: what was taken from it.

- Martin Fowler, *Refactoring: Improving the Design of Existing Code*, 2nd ed., Addison-Wesley, 2018.
  Definition of refactoring, small steps under tests, smell catalog (ch. 3), refactoring catalog.
  Online catalog: https://refactoring.com/catalog/
- Michael Feathers, *Working Effectively with Legacy Code*, Prentice Hall, 2004. Characterization
  tests, seams, getting legacy code under test before changing it.
- Robert C. Martin, *Clean Code*, Prentice Hall, 2008. Naming (ch. 2), functions (ch. 3), comments
  (ch. 4), error handling (ch. 7), command-query separation.
- John Ousterhout, *A Philosophy of Software Design*, 2nd ed., Yaknyam Press, 2021. Deep modules,
  "define errors out of existence", comments that describe what is not obvious, critique of
  over-splitting functions (counterweight to rule CC-5).
- Kent Beck, *Tidy First?*, O'Reilly, 2023. Separate structure changes from behavior changes in
  different commits.
- Bertrand Meyer, *Object-Oriented Software Construction*, 2nd ed., Prentice Hall, 1997.
  Command-query separation principle.
- Gary Bernhardt, "Boundaries" talk, 2012 (functional core, imperative shell); origin of rule CC-9.

Field lessons, kept as principles: error handling starts from a complete state table with one
test per row; a test that fabricates the expected exception proves the hypothesis, not the runtime.
