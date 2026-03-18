"""Entry point for running the message processor worker."""

import asyncio
import logging
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

from src.workers.message_processor import UnifiedMessageProcessor


async def main():
    processor = UnifiedMessageProcessor()
    try:
        await processor.start()
    except KeyboardInterrupt:
        pass
    finally:
        await processor.stop()


if __name__ == "__main__":
    asyncio.run(main())
