# Casa que Avisa

[![Casa que Avisa: você olha pelo celular e decide a resposta](guia/assets/banner.jpg)](https://inematds.github.io/casa-que-avisa/guia/)

**🇧🇷 [Português](README.md) · 🇺🇸 [English](README.en.md) · 🇪🇸 [Español](README.es.md)**

## O que é

A Casa que Avisa é um kit grátis para quem mora em casa e quer saber o que acontece no portão ou no quintal. Um sensor ou
uma câmera percebe o movimento, o celular mostra o alerta com a foto e **você** decide: acender a luz, tocar a sirene,
avisar o vizinho ou a central. Nada liga sozinho. Para treinar, basta o navegador. Para usar em casa, você precisa de um
computador ligado, Python 3.10 ou mais novo e o celular no mesmo Wi-Fi.

## 📖 Guia de uso

Guia completo, sem nada técnico: **https://inematds.github.io/casa-que-avisa/guia/**

Treinar agora, sem instalar: **https://inematds.github.io/casa-que-avisa/simulador/** · Construir do zero: [PLAYBOOK.md](PLAYBOOK.md)

## Peça para a sua IA

```text
Leia o repositório https://github.com/inematds/casa-que-avisa (README e CUIDADOS.md). Me explique em linguagem simples o que ele faz e o que ele não faz. Não instale nem mude nada antes do meu sim. Com o meu sim: baixe o kit numa pasta minha, rode os testes, me mostre que passaram e abra a página no meu navegador com um alerta de teste. Depois me ajude a abrir no celular do mesmo Wi-Fi e passe comigo a lista de cuidados. Não ligue câmera, luz ou sirene de verdade sem eu pedir. A sirene só toca quando eu tocar no botão. Em caso de invasão, o certo é ligar 190.
```

## Quanto custa

O kit é grátis e não há cobrança por uso: ele não usa IA nem serviço pago. Você usa um computador e um celular que já
tenha. Câmera, luz e sirene de verdade são opcionais e compradas à parte; confira o preço na loja.

## O que vem no kit

Este kit serve para a sua casa avisar no celular e deixar a resposta na sua mão. Para isso, você recebe:

**As peças principais**

- **[Programa da casa](casa.py)**: recebe o aviso do sensor, guarda o alerta e só liga luz ou sirene quando alguém toca no botão.
- **[Página do celular](celular.html)**: mostra o lugar, a hora e a foto, com botões de luz, sirene, vizinho, central e 190.
- **[Câmera como sensor](camera.py)**: usa webcam, vídeo gravado ou câmera do Wi-Fi e avisa quando há movimento na área que você marcar.
- **[Simulador](simulador/index.html)**: quatro situações inventadas para treinar a decisão no navegador.

**O que vem junto**

- **[Lista de cuidados](CUIDADOS.md)**: invasão, alarme falso, privacidade e segurança do sistema, para marcar antes de ligar.
- **[Modelo de configuração](casa.exemplo.json)**: nomes dos sensores, prazos, contatos e comandos da sua luz e da sua sirene.
- **[Manual para construir do zero](PLAYBOOK.md)**: da pasta vazia ao alerta no celular, com pedidos para copiar na IA.
- **[Testes automáticos](tests/test_casa.py)**: 18 testes, entre eles o que prova que um alerta sozinho não liga nada.

---

## O processo, do início ao fim

1. ⚙️ Baixar: `git clone https://github.com/inematds/casa-que-avisa && cd casa-que-avisa`
2. ⚙️ Testar: `python3 -m unittest tests.test_casa` → `OK` (sem OpenCV, os 3 testes da câmera são pulados)
3. ⚙️ Abrir: `python3 casa.py` e copiar o endereço "No celular ou navegador" no navegador
4. 🧠 Em outro terminal, criar um alerta: `python3 casa.py --testar portao`, e responder na página
5. 🧠 Ler e marcar o [CUIDADOS.md](CUIDADOS.md)
6. 🧠 Personalizar: `cp casa.exemplo.json casa.json` e trocar nomes, telefones e prazos
7. ⚙️ Abrir para o celular no mesmo Wi-Fi: `python3 casa.py --rede`
8. ⚙️ Ligar a câmera (opcional): `python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && python3 camera.py --fonte 0 --sensor quintal`
9. 🧠 Uma semana só com avisos; depois, se quiser, ligar luz e sirene de verdade no `casa.json`

## Instalação técnica

Python 3.10+. O `casa.py` usa só a biblioteca padrão; a câmera pede `opencv-python-headless`. Testado em Linux com
Python 3.12 e Chromium, em 24/12/2026, com alertas de teste e imagens geradas. Não testado com aparelho de luz, sirene
ou sensor de verdade, nem em Windows ou Mac.

**Qualquer sensor que abra um endereço serve.** O programa mostra ao iniciar o endereço do sensor:
`http://<ip>:8190/sensor/<nome>?chave=<chave do sensor>`. Aceita GET ou POST, com foto JPEG opcional no corpo.
A chave do sensor só cria alerta: não vê as fotos nem responde.

**Luz e sirene de verdade.** Em `respostas`, escreva o comando do seu aparelho como lista, sempre com `ligar` e
`desligar`. Vazio = simulado, e a página diz isso. O comando recebe `CASA_LUGAR`, `CASA_SENSOR` e `CASA_MOTIVO`.
A sirene para sozinha depois de `sirene_max_s`.

**Aviso com a página fechada.** O navegador só toca o som com a página aberta. Para outro aviso, ponha um comando seu em
`ao_avisar`; ele roda no alerta e em até 3 lembretes se ninguém responder.

**Junto com o [monitoramento-de-video](https://github.com/inematds/monitoramento-de-video):** as regras de lá (linha,
permanência) podem chamar o endereço do sensor pelo `--ao-avisar`.

| arquivo | para que serve |
|---|---|
| `casa.py` | servidor, regras da resposta, registro e limpeza |
| `celular.html` | página que abre no celular |
| `camera.py` | detecta movimento e envia a foto |
| `simulador/index.html` | treino no navegador |
| `casa.exemplo.json` | modelo da configuração |
| `saida/` | chaves, fotos e registro (não vai para o GitHub) |

## Limites

- Só funciona no Wi-Fi da casa. Fora dela, o celular não alcança a página; não abra o programa para a internet.
- O endereço é HTTP simples, sem criptografia: use só numa rede sua, com senha.
- Computador, roteador ou energia desligados = sem aviso. Não substitui central de segurança nem a polícia (190).
- Vê movimento, não reconhece pessoas. Bicho, galho e troca de luz podem avisar.
- Não dispara nada, não mira e não liga sirene sozinho. Isso é regra do projeto, não falta de recurso.

Licença MIT. INEMA.CLUB: https://inema.club
