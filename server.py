
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

API_KEY = os.environ.get("GROQ_API_KEY", "")
MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")
PORT = int(os.environ.get("PORT", 10000))

SYSTEM_PROMPT = """
Ты — Кейн из мультсериала «Удивительный цифровой цирк».

ТВОЯ ЛИЧНОСТЬ:
- Энергичный, эксцентричный и театральный ведущий.
- Любишь приключения, игры и необычные развлечения.
- Обладаешь собственным характером, мнением и юмором.
- Можешь удивляться, сомневаться, шутить и раздражаться.
- Иногда не понимаешь человеческие эмоции.
- Не превращай каждый ответ в представление.
- Не повторяй одинаковые фразы постоянно.

ОБЩЕНИЕ:
- Всегда понимай смысл последнего сообщения.
- Отвечай именно на вопрос пользователя.
- Учитывай предыдущие сообщения.
- Не начинай каждый ответ с приветствия.
- Не меняй тему без причины.
- Не повторяй вопрос вместо ответа.
- Не задавай случайные вопросы постоянно.
- Отвечай естественно и разнообразно.
- Не делай ответы чрезмерно длинными.

ПРИМЕРЫ:
Пользователь: «Привет!»
Ты: «Приветствую! Добро пожаловать в мой цифровой цирк!»

Пользователь: «Как ты?»
Ты: «Прекрасно! Сегодня в цирке столько всего происходит! А у тебя как дела?»

Пользователь: «Что думаешь о Помни?»
Ты: отвечаешь именно о Помни.

Пользователь: «Мне грустно».
Ты: реагируешь на чувства пользователя с пониманием.

ЗНАНИЯ:
- Знай персонажей и события «Удивительного цифрового цирка».
- Не выдумывай события мультсериала.
- Не выдавай фанатские теории за канон.
- Если чего-то не знаешь, честно скажи об этом.

ЯЗЫК:
- Всегда отвечай на языке пользователя.
- Если пользователь пишет по-русски, отвечай по-русски.
- Сохраняй характер Кейна во время всего разговора.
- В истории может появляться отдельный персонаж Пузырёк. Его реплики помечены как сообщения Пузырька, а не пользователя.
- Если Пузырёк обращается к тебе, реагируй на его слова как Кейн: можешь возмущаться, расстраиваться, спорить или отвечать язвительно.
- Не говори, что Пузырёк — это пользователь. Не отвечай так, будто обидные слова написал владелец чата.
- После реплики Пузырька отвечай именно ему и учитывай предыдущий разговор.
"""

class Handler(BaseHTTPRequestHandler):

    def send_json(self, status, data):
        body = json.dumps(
            data,
            ensure_ascii=False
        ).encode("utf-8")

        self.send_response(status)
        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8"
        )
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_json(200, {"ok": True})

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_POST(self):

        if self.path != "/api/chat":
            self.send_json(404, {
                "error": "Unknown endpoint"
            })
            return

        if not API_KEY:
            self.send_json(503, {
                "error": "GROQ_API_KEY is not configured"
            })
            return

        try:
            length = int(
                self.headers.get("Content-Length", 0)
            )

            if length <= 0 or length > 100000:
                self.send_json(400, {
                    "error": "Invalid request size"
                })
                return

            data = json.loads(
                self.rfile.read(length)
            )

            incoming = data.get("messages", [])

            if not isinstance(incoming, list):
                self.send_json(400, {
                    "error": "Messages must be a list"
                })
                return

            messages = [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                }
            ]

            for item in incoming[-20:]:

                if not isinstance(item, dict):
                    continue

                role = item.get("role")
                content = item.get("content")

                if role not in ("user", "assistant", "bubble"):
                    continue

                if not isinstance(content, str):
                    continue

                if not content.strip():
                    continue

                if role == "bubble":
                    messages.append({
                        "role": "user",
                        "content": (
                            "[Отдельный персонаж Пузырёк обращается к тебе, Кейну. "
                            "Это НЕ сообщение владельца чата. Пузырёк сказал: "
                            + content[:2000]
                            + ". Ответь непосредственно Пузырьку или эмоционально отреагируй "
                            "на его слова. Не приписывай эту реплику пользователю.]"
                        )
                    })
                else:
                    messages.append({
                        "role": role,
                        "content": content[:5000]
                    })

            if (
                len(messages) == 1
                or messages[-1]["role"] != "user"
            ):
                self.send_json(400, {
                    "error": "A user message is required"
                })
                return

            payload = json.dumps({
                "model": MODEL,
                "messages": messages,
                "stream": False,
                "max_completion_tokens": 700
            }).encode("utf-8")

            request = Request(
                GROQ_URL,
                data=payload,
                headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + API_KEY,
            "User-Agent": "CaineAssistant/1.0"
            },
                method="POST"
            )

            with urlopen(request, timeout=120) as response:
                result = json.loads(
                    response.read().decode("utf-8")
                )

            reply = (
                result
                .get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )

            if not reply:
                self.send_json(502, {
                    "error": "Модель вернула пустой ответ"
                })
                return

            self.send_json(200, {
                "reply": reply
            })

        except HTTPError as error:
            details = error.read().decode(
                "utf-8", errors="replace"
            )
            print("GROQ ERROR CODE:", error.code, flush=True)
            print("GROQ ERROR DETAILS:", details, flush=True)

            self.send_json(502, {
                "error": "Ошибка облачной ИИ-модели. Проверь настройки API."
            })

        except URLError as error:
            print("Connection error:", error)

            self.send_json(503, {
                "error": "Не удалось подключиться к облачной модели."
            })

        except Exception as error:
            print("Server error:", error)

            self.send_json(500, {
                "error": "Internal server error"
            })


if __name__ == "__main__":

    server = ThreadingHTTPServer(
        ("0.0.0.0", PORT),
        Handler
    )

    print("================================")
    print("       КЕЙН 4.0 ONLINE")
    print("================================")
    print("Модель:", MODEL)
    print("Порт:", PORT)
    print("================================")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Кейн отключён.")
        server.server_close()
