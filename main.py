"""
Launcher — validates API credentials, initialises DB, then runs bots.
Admin bot is optional — only starts if ADMIN_BOT_TOKEN is a valid token.
"""
import asyncio
import logging
import re

from telethon import TelegramClient
from telethon.errors import ApiIdInvalidError

import database as db
import bot as user_bot_module
from config import API_ID, API_HASH, SESSIONS_DIR, ADMIN_BOT_TOKEN

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TOKEN_RE = re.compile(r"^\d{6,12}:[A-Za-z0-9_-]{35,}$")


def admin_token_valid() -> bool:
    return bool(ADMIN_BOT_TOKEN and TOKEN_RE.match(ADMIN_BOT_TOKEN.strip()))


async def validate_api_credentials() -> bool:
    import os
    test_session = os.path.join(SESSIONS_DIR, "_cred_test")
    client = TelegramClient(test_session, API_ID, API_HASH)
    try:
        logger.info(f"Validating Telethon credentials (API_ID={API_ID})…")
        await client.connect()
        await client.get_me()
        logger.info("✅ API credentials are valid.")
        return True
    except ApiIdInvalidError:
        logger.error(
            "❌ TELEGRAM_API_ID / TELEGRAM_API_HASH are INVALID.\n"
            f"   API_ID in use : {API_ID}\n"
            "   Go to https://my.telegram.org → 'API development tools'\n"
            "   and update your environment variables."
        )
        return False
    except Exception as ex:
        logger.warning(f"Credential check skipped due to: {ex}")
        return True
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass
        import glob, os
        for f in glob.glob(test_session + "*"):
            try:
                os.remove(f)
            except Exception:
                pass


async def main():
    await validate_api_credentials()

    await db.init_db()
    logger.info("Database initialised.")

    await user_bot_module.reload_custom_buttons()
    await user_bot_module.reload_plans()
    logger.info("Custom buttons + plans loaded.")

    user_app = user_bot_module.build_app()

    run_admin = admin_token_valid()
    if run_admin:
        import admin_bot as admin_bot_module
        admin_app = admin_bot_module.build_app()
    else:
        logger.warning("ADMIN_BOT_TOKEN not set or invalid — admin bot will NOT start. Only user bot is running.")
        admin_app = None

    await user_app.initialize()
    if admin_app:
        await admin_app.initialize()

    await user_app.start()
    if admin_app:
        await admin_app.start()

    await user_app.updater.start_polling(
        drop_pending_updates=True,
        allowed_updates=["message", "callback_query"],
    )
    if admin_app:
        await admin_app.updater.start_polling(
            drop_pending_updates=True,
            allowed_updates=["message", "callback_query"],
        )

    if admin_app:
        logger.info("✅ Both bots running.")
    else:
        logger.info("✅ User bot running (admin bot skipped).")

    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        logger.info("Shutting down…")
        await user_app.updater.stop()
        await user_app.stop()
        await user_app.shutdown()
        if admin_app:
            await admin_app.updater.stop()
            await admin_app.stop()
            await admin_app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
