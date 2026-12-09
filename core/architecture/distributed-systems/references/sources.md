# Sources: distributed-systems

- Marc Brooker, "Timeouts, retries, and backoff with jitter", Amazon Builders' Library.
  https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/ . Timeouts from
  downstream latency percentiles, retry only idempotent operations, capped backoff, jitter, retry at
  one layer.
- Marc Brooker, "Exponential Backoff And Jitter", AWS Architecture Blog, 2015.
  https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/ . Full, equal and
  decorrelated jitter compared; no-jitter performs worst.
- Pat Helland, "Idempotence Is Not a Medical Condition", ACM Queue 10(4), 2012.
  https://queue.acm.org/detail.cfm?id=2187821 . Retried messages are normal; idempotent processing.
- Pat Helland, "Life beyond Distributed Transactions: an Apostate's Opinion", CIDR 2007 (ACM Queue
  14(5), 2016). Entities, activities, at-least-once messaging without distributed transactions.
- J. Jena, S. Dalal et al., "The Idempotency-Key HTTP Header Field", IETF httpapi WG Internet-Draft
  (draft-ietf-httpapi-idempotency-key-header). https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/ .
  Key semantics, fingerprint mismatch rejected. Still a draft: cite as such.
- Hector Garcia-Molina, Kenneth Salem, "Sagas", Proc. ACM SIGMOD 1987, pp. 249-259,
  doi:10.1145/38713.38742. Long-lived transactions as sequences with compensating transactions.
- Michael T. Nygard, *Release It!*, 2nd ed., Pragmatic Bookshelf, 2018. Circuit breaker, timeouts,
  bulkheads, steady state, stability antipatterns.
- Martin Kleppmann, *Designing Data-Intensive Applications*, O'Reilly, 2017. Ch. 8 (trouble with
  distributed systems), ch. 9 (consistency and consensus), ch. 11 (stream processing,
  exactly-once as idempotence plus atomic commit).
- Leslie Lamport, "Time, Clocks, and the Ordering of Events in a Distributed System", CACM 21(7),
  1978. Ordering without global clocks.
- Chris Richardson, *Microservices Patterns*, Manning, 2018. Transactional outbox, saga
  orchestration and choreography, idempotent consumer. Pattern pages: https://microservices.io/patterns/data/transactional-outbox.html
- Apache Kafka documentation, "Message Delivery Semantics" and transactions.
  https://kafka.apache.org/documentation/#semantics . At-least-once, idempotent producer,
  transactional read-process-write.
- Google, *Site Reliability Engineering*, O'Reilly, 2016, ch. 21 "Handling Overload" and ch. 22
  "Addressing Cascading Failures". https://sre.google/sre-book/addressing-cascading-failures/ .
  Retry budgets, deadline propagation, load shedding.
- Reactive Streams specification 1.0.4. https://www.reactive-streams.org/ . Backpressure by demand
  signaling.

Field lessons, kept as principles: transient errors are a closed list (network, 408, 429,
5xx); a 200 without confirmation never becomes success; a test that fabricates the exception proves
the hypothesis, not the runtime: prove against the real resource.
