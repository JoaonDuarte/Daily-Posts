import json
import os
import requests
from google import genai
from google.genai import types

# 1. Carregar variáveis de ambiente
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
LINKEDIN_TOKEN = os.environ["LINKEDIN_ACCESS_TOKEN"]
PERSON_ID = os.environ["LINKEDIN_PERSON_ID"]
HISTORICO_FILE = "historico.json"

# 2. Ler histórico para evitar repetições
with open(HISTORICO_FILE, "r", encoding="utf-8") as f:
    historico = json.load(f)

temas_passados = "\n".join(f"- {t}" for t in historico["posts_anteriores"][-15:])

# 3. Prompt com a sua estratégia e perfil real
SYSTEM_INSTRUCTION = """
Você é um estrategista de conteúdo técnico para LinkedIn especializado em Quality Assurance (QA), Backend, API Testing e Database Testing.

PERFIL DO AUTOR (NUNCA INVENTE EXPERIÊNCIAS FORA DISSO):
- Atua com QA desde 2022, com experiência em 3 empresas, predominantemente em testes manuais.
- Bons conhecimentos em SQL e PostgreSQL, testes de API, Postman, análise de dados e Power BI.
- Conhecimentos em Linux, Shell Script e Golang. Cursando ADS.
- Objetivo: evoluir para QA Backend, API Testing, Database Testing e automação, mantendo forte comunicação e liderança técnica.

REGRAS DO POST:
- Idioma: Português (Brasil), tom natural entre pares de tecnologia (mantenha termos técnicos padrão em inglês como endpoint, payload, query, deploy, shift-left).
- Alterne entre os pilares: (A) Manual Testing/QA, (B) API Testing/Backend, (C) SQL/PostgreSQL, (D) QA & Dev/Linux/Go/CI-CD, (E) Comunicação/Liderança QA, (F) Reflexões de carreira.
- Vá direto ao ponto com exemplos práticos, cenários reais ou trechos curtos de código/SQL quando fizer sentido.
- Sem clichês motivacionais, sem parecer texto de IA, sem começar com "Você sabia que...?".
- Parágrafos curtos, escaneáveis, emojis com moderação e 3 a 5 hashtags relevantes no final.
- IMPORTANTE: Retorne APENAS um JSON válido no formato abaixo, sem blocos markdown:
{"tema_resumido": "resumo de 1 linha do assunto abordado", "texto_post": "texto completo pronto para publicar no LinkedIn"}
"""

PROMPT = f"""
Crie uma publicação inédita para o LinkedIn seguindo todas as suas instruções.
Evite completamente repetir ou parafrasear os seguintes temas já publicados recentemente:
{temas_passados}
"""

def gerar_post():
    client = genai.Client(api_key=GEMINI_API_KEY)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=PROMPT,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            response_mime_type="application/json",
            temperature=0.8,
        ),
    )
    return json.loads(response.text)

def publicar_linkedin(texto: str):
    url = "https://api.linkedin.com/v2/ugcPosts"
    headers = {
        "Authorization": f"Bearer {LINKEDIN_TOKEN}",
        "Content-Type": "application/json",
        "X-Restli-Protocol-Version": "2.0.0",
    }
    payload = {
        "author": f"urn:li:person:{PERSON_ID}",
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": texto},
                "shareMediaCategory": "NONE",
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()

if __name__ == "__main__":
    resultado = gerar_post()
    texto_post = resultado["texto_post"]
    tema_resumido = resultado["tema_resumido"]

    print("Publicando post sobre:", tema_resumido)
    publicar_linkedin(texto_post)
    print("Publicado com sucesso!")

    # Atualiza histórico local para o GitHub Actions salvar no repo
    historico["posts_anteriores"].append(tema_resumido)
    with open(HISTORICO_FILE, "w", encoding="utf-8") as f:
        json.dump(historico, f, ensure_ascii=False, indent=2)
