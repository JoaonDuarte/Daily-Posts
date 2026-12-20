import io
import json
import os
import textwrap
import threading
import time
import traceback
from datetime import datetime

import requests
from flask import Flask, jsonify, request
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFont

app = Flask(__name__)

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
LINKEDIN_TOKEN = os.environ["LINKEDIN_ACCESS_TOKEN"]
PERSON_ID = os.environ["LINKEDIN_PERSON_ID"]
CRON_SECRET = os.environ["CRON_SECRET"]

PILARES = {
    0: "Pilar A - Manual Testing & QA (Testes Exploratórios, Risk-Based Testing, Root Cause Analysis, Estratégia de Testes)",
    1: "Pilar B - API Testing & Backend (REST APIs, Status Codes, Postman, Negative Testing, Boundary Value Analysis, IDOR)",
    2: "Pilar C - SQL & Database Testing (PostgreSQL, JOINs, CTEs, Integridade de Dados, Triggers, Investigação de defeitos no banco)",
    3: "Pilar D - QA & Desenvolvimento (Linux, Shell Script, Golang, CI/CD, Git, Shift-Left Testing, Automação)",
    4: "Pilar E - Comunicação & Liderança QA (Reporte de bugs técnico, Critérios de aceitação, Colaboração QA e Devs)",
    5: "Pilar F - Reflexões & Carreira QA (Evolução de QA Manual para QA Técnico, Pensamento crítico, Erros comuns)",
    6: "Pilar C ou B - Caso prático real combinando validação de API com conferência de dados no PostgreSQL",
}

SYSTEM_INSTRUCTION = """
Você é um estrategista de conteúdo técnico para LinkedIn especializado em Quality Assurance (QA), Backend, API Testing e Database Testing.

PERFIL DO AUTOR (NUNCA INVENTE EXPERIÊNCIAS FORA DISSO):
- Atua com QA desde 2022, com experiência em 3 empresas, predominantemente em testes manuais.
- Bons conhecimentos em SQL e PostgreSQL, testes de API, Postman, análise de dados e Power BI.
- Conhecimentos em Linux, Shell Script e Golang. Cursando ADS.
- Objetivo: evoluir para QA Backend, API Testing, Database Testing e automação, mantendo forte comunicação e liderança técnica.

REGRAS DO POST:
- Idioma: Português (Brasil), tom natural entre pares de tecnologia (mantenha termos técnicos padrão em inglês como endpoint, payload, query, deploy, shift-left).
- Vá direto ao ponto com exemplos práticos, cenários reais ou trechos curtos de código/SQL quando fizer sentido.
- Sem clichês motivacionais, sem parecer texto de IA, sem começar com "Você sabia que...?".
- Parágrafos curtos, escaneáveis, emojis com moderação e 3 a 5 hashtags relevantes no final.
- Retorne APENAS um JSON válido com 2 chaves:
  1. "tema": título curto e objetivo (até 8 palavras) para aparecer no card visual do post
  2. "texto_post": texto completo pronto para o LinkedIn
"""


def gerar_conteudo(pilar_do_dia: str) -> dict:
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
    Crie uma publicação inédita para o LinkedIn focada especificamente no tema: {pilar_do_dia}.
    Traga um ângulo específico, prático e diferente de introduções genéricas.
    Data de referência para variar o exemplo: {datetime.now().strftime('%d/%m/%Y')}.
    """

    modelos = [
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
    ]
    ultimo_erro = None
    for modelo in modelos:
        for tentativa in range(2):
            try:
                response = client.models.generate_content(
                    model=modelo,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION,
                        response_mime_type="application/json",
                        temperature=0.85,
                    ),
                )
                texto_limpo = response.text.strip()
                if texto_limpo.startswith("```"):
                    texto_limpo = (
                        texto_limpo.removeprefix("```json")
                        .removeprefix("```")
                        .removesuffix("```")
                        .strip()
                    )
                return json.loads(texto_limpo)
            except Exception as e:
                ultimo_erro = e
                print(f"Modelo {modelo} indisponível (tentativa {tentativa + 1}/2): {e}")
                time.sleep(3)

    raise ultimo_erro


def gerar_imagem_card(titulo: str, pilar: str) -> bytes | None:
    try:
        largura, altura = 1200, 628  # Proporção ideal para o feed do LinkedIn
        img = Image.new("RGB", (largura, altura), color="#0D1117")
        draw = ImageDraw.Draw(img)

        # Borda lateral de destaque
        draw.rectangle([0, 0, 14, altura], fill="#38BDF8")

        # Carrega fonte padrão do Linux (ou fallback)
        try:
            font_tag = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
            font_titulo = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 48)
            font_footer = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 22)
        except Exception:
            font_tag = font_titulo = font_footer = ImageFont.load_default()

        # Tag do Pilar no topo
        tag_texto = pilar.split("-")[0].strip().upper() if "-" in pilar else "QA & BACKEND"
        draw.text((80, 90), f"// {tag_texto}", fill="#38BDF8", font=font_tag)

        # Título quebrado em linhas
        linhas = textwrap.wrap(titulo, width=30)
        y = 190
        for linha in linhas[:4]:
            draw.text((80, y), linha, fill="#F8FAFC", font=font_titulo)
            y += 68

        # Rodapé minimalista
        draw.line([(80, altura - 110), (largura - 80, altura - 110)], fill="#1E293B", width=2)
        draw.text(
            (80, altura - 80),
            "Quality Assurance  •  API Testing  •  PostgreSQL",
            fill="#94A3B8",
            font=font_footer,
        )

        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        return buffer.getvalue()
    except Exception as e:
        print(f"Aviso: falha ao gerar card com Pillow ({e}). Seguindo apenas com texto.")
        return None


def upload_imagem_linkedin(image_bytes: bytes) -> str | None:
    try:
        # Passo 1: Registrar upload
        register_url = "https://api.linkedin.com/v2/assets?action=registerUpload"
        headers = {
            "Authorization": f"Bearer {LINKEDIN_TOKEN}",
            "Content-Type": "application/json",
        }
        register_payload = {
            "registerUploadRequest": {
                "recipes": ["urn:li:digitalmediaRecipe:feedshare-image"],
                "owner": f"urn:li:person:{PERSON_ID}",
                "serviceRelationships": [
                    {
                        "relationshipType": "OWNER",
                        "identifier": "urn:li:userGeneratedContent",
                    }
                ],
            }
        }
        reg_resp = requests.post(register_url, headers=headers, json=register_payload, timeout=30)
        reg_resp.raise_for_status()
        reg_data = reg_resp.json()

        upload_url = reg_data["value"]["uploadMechanism"][
            "com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest"
        ]["uploadUrl"]
        asset_urn = reg_data["value"]["asset"]

        # Passo 2: Enviar bytes da imagem detectando PNG ou JPEG automaticamente
        content_type = "image/png" if image_bytes.startswith(b"\x89PNG") else "image/jpeg"
        upload_headers = {
            "Authorization": f"Bearer {LINKEDIN_TOKEN}",
            "Content-Type": content_type,
        }
        up_resp = requests.put(upload_url, headers=upload_headers, data=image_bytes, timeout=30)
        up_resp.raise_for_status()

        return asset_urn
    except Exception as e:
        print(f"Aviso: falha no upload da imagem ({e}). Seguindo apenas com texto.")
        return None


def publicar_linkedin(texto: str, asset_urn: str | None = None):
    url = "https://api.linkedin.com/v2/ugcPosts"
    headers = {
        "Authorization": f"Bearer {LINKEDIN_TOKEN}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
    }

    if asset_urn:
        share_content = {
            "shareCommentary": {"text": texto},
            "shareMediaCategory": "IMAGE",
            "media": [
                {
                    "status": "READY",
                    "description": {"text": "Ilustração técnica sobre Quality Assurance"},
                    "media": asset_urn,
                    "title": {"text": "QA & Software Testing"},
                }
            ],
        }
    else:
        share_content = {
            "shareCommentary": {"text": texto},
            "shareMediaCategory": "NONE",
        }

    payload = {
        "author": f"urn:li:person:{PERSON_ID}",
        "lifecycleState": "PUBLISHED",
        "specificContent": {"com.linkedin.ugc.ShareContent": share_content},
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()


def executar_postagem():
    try:
        print("Iniciando execução em background...")
        pilar_hoje = PILARES[datetime.now().weekday()]
        conteudo = gerar_conteudo(pilar_hoje)

        if isinstance(conteudo, str):
            conteudo = json.loads(
                conteudo.strip().removeprefix("```json").removesuffix("```").strip()
            )

        asset_urn = None
        image_bytes = gerar_imagem_card(
            conteudo.get("tema", "Quality Assurance na Prática"),
            pilar_hoje,
        )
        if image_bytes:
            print(f"Card gerado ({len(image_bytes)} bytes). Enviando ao LinkedIn...")
            asset_urn = upload_imagem_linkedin(image_bytes)
        else:
            print("Sem imagem gerada. Publicando apenas texto.")

        resultado = publicar_linkedin(conteudo["texto_post"], asset_urn)
        print(
            f"Post publicado com sucesso | Pilar: {pilar_hoje} | Imagem: {bool(asset_urn)} | ID: {resultado.get('id')}"
        )

    except Exception as e:
        print(f"ERRO ao publicar em background: {e}")
        traceback.print_exc()


@app.route("/postar", methods=["GET", "POST"])
def trigger_post():
    token_recebido = request.args.get("key") or request.headers.get("X-Cron-Secret")
    if token_recebido != CRON_SECRET:
        return "Nao autorizado", 401

    threading.Thread(target=executar_postagem).start()
    return "OK", 200


@app.route("/", methods=["GET"])
def health():
    return "OK", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
