# RabbitMQ Infrastructure

Used as the Celery broker and asynchronous domain-event bus between services.

- AMQP Port: `5672`
- Management UI Port: `15672`
- Config: [rabbitmq.conf](rabbitmq.conf)

*(Note: When running locally via `runserver` without Docker, `development.py` does not require RabbitMQ unless executing async Celery worker tasks.)*
