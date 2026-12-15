import logging
import time

import psycopg
from confluent_kafka import KafkaException

from salesforecast.config import Settings
from salesforecast.forecast_service import service
from salesforecast.streaming.consumer import process, subscribe
from salesforecast.streaming.producer import ensure_topic

log = logging.getLogger(__name__)


def main() -> None:
    cfg = Settings()
    cfg.configure_logging()
    engine = service()
    while True:
        consumer = None
        try:
            ensure_topic(cfg)
            consumer = subscribe(cfg)
            log.info("topic=%s group=%s", cfg.kafka_sales_topic, cfg.kafka_consumer_group)
            while True:
                messages = consumer.consume(2000, timeout=1)
                if messages:
                    process(consumer, messages, engine)
        except (KafkaException, psycopg.OperationalError) as error:
            log.warning("Connexion interrompue (%s), reprise dans 3 s", type(error).__name__)
        finally:
            if consumer is not None:
                consumer.close()
        time.sleep(3)


log = logging.getLogger(__name__)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log.info("Arrêt du Consumer")
