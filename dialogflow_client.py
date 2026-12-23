import asyncio
import logging

from google.api_core.exceptions import GoogleAPIError
from google.auth.exceptions import GoogleAuthError
from google.cloud import dialogflow_v2

logger = logging.getLogger(__name__)


class Dialogflow:
    def __init__(self, project_id: str):
        self.project_id = project_id
        try:
            self.client = dialogflow_v2.SessionsClient()
        except GoogleAuthError:
            raise SystemExit("Не удалось загрузить учётные данные Google для Dialogflow.") from None

    async def answer(self, session_id: str, text: str) -> str:
        if len(text) > 256:
            return ""
        request = dialogflow_v2.DetectIntentRequest(
            session=self.client.session_path(self.project_id, session_id),
            query_input=dialogflow_v2.QueryInput(
                text=dialogflow_v2.TextInput(text=text, language_code="ru"),
            ),
        )
        try:
            response = await asyncio.to_thread(self.client.detect_intent, request=request, timeout=5)
        except (GoogleAPIError, GoogleAuthError) as error:
            logger.warning("Ошибка Dialogflow: %s", type(error).__name__)
            return ""
        return response.query_result.fulfillment_text.strip()
