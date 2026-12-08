# Selected architecture

Microservices with asynchronous publish-subscribe messaging. NGINX routes customer-facing HTTP requests to Customer, Billing and Notification services. Customer Service owns customer identity and telecom operations, Billing Service owns bills and payment orchestration, and Notification Service owns delivery records. External provisioning and payment are mock REST services. Each business service owns its MySQL schema and user. Docker DNS provides stable service names in the prototype; there is no external service registry or ESB.

The two alternatives for the report are a layered monolith and ESB-based SOA. The selected approach combines REST request/reply for direct operations with AMQP publish/subscribe for best-effort notifications. Topic routing and per-channel queues allow independently scaled workers. Full ESB capabilities are not needed for two RESTful external systems. A single host, database server, gateway and broker are prototype limitations.

Phase 1 establishes topology, schemas and health checks only. Authentication, orchestration, business endpoints, message publication/consumption, retry policy, payment mock checkout, and frontend are not implemented yet. The dead-letter channel is declared, but will only be used when consumers are implemented.
