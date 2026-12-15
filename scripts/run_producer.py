import argparse
import logging
from datetime import date

import psycopg
from confluent_kafka import KafkaException

from salesforecast.config import Settings
from salesforecast.streaming.producer import replay

log = logging.getLogger(__name__)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rejouer les ventes de train.csv")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--days", type=int, choices=range(1, 46), metavar="1..45")
    group.add_argument("--repeat", type=date.fromisoformat)
    args = parser.parse_args()
    cfg = Settings()
    cfg.configure_logging()
    try:
        replay(cfg, args.days, args.repeat)
    except (KafkaException, psycopg.Error, RuntimeError, TimeoutError, LookupError, ValueError) as error:
        log.error(
            "Replay interrompu (%s). Relancez après correction. %s",
            type(error).__name__,
            "" if isinstance(error, psycopg.Error) else error,
        )
        raise SystemExit(1) from None
