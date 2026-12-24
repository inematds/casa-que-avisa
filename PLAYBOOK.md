# Playbook: da pasta vazia à casa que avisa

## 1. O que você vai construir

Um programa que recebe o aviso de um sensor, mostra no celular e só liga luz ou sirene quando uma pessoa toca no botão.
Roda no seu computador, dentro do Wi-Fi da casa.

```
sensor ou câmera ──► casa.py ──► página no celular ──► VOCÊ decide ──► luz · sirene · vizinho · central
                        │                                    └──► invasão: ligar 190
                        └──► registro.csv e fotos (somem em 7 dias)
```

**A regra que não muda:** alerta nunca vira ação sozinho. As únicas respostas físicas são luz e sirene.

## 2. Antes de começar

- Python 3.10 ou mais novo e um navegador. Para a câmera, uma webcam.
- Custo: grátis. Se usar Claude Code ou Codex para construir, vale a assinatura que você já tem.
- Testado em Linux, Python 3.12, em 24/12/2026. Windows e Mac não foram testados.

## 3. A árvore final

```
casa-que-avisa/
├── casa.py               servidor e regras da resposta
├── celular.html          página do celular
├── camera.py             câmera como sensor (opcional)
├── casa.exemplo.json     modelo da configuração
├── simulador/index.html  treino no navegador
├── tests/test_casa.py    18 testes
├── CUIDADOS.md           lista para marcar antes de ligar
├── requirements.txt      só para a câmera
└── saida/                chaves, fotos e registro (criada sozinha)
```

## 4. Passos

### Passo 1: a pasta e a configuração
🧠 você · Objetivo: dizer quais lugares da casa avisam.

```bash
mkdir casa-que-avisa && cd casa-que-avisa && git init && mkdir tests simulador
printf 'saida/\ncasa.json\n__pycache__/\n.venv/\n' > .gitignore
```

Crie `casa.exemplo.json` com o conteúdo do [arquivo do repo](casa.exemplo.json) (21 linhas).

Conferência: `python3 -m json.tool casa.exemplo.json > /dev/null && echo ok` → `ok`

### Passo 2: as regras, sem rede e sem tela
🤖 Claude Code ou Codex · Objetivo: provar primeiro que nada liga sozinho.

```text
Crie casa.py só com a biblioteca padrão do Python 3.10. Classe Casa(cfg, saida, relogio) com: alertar(sensor, foto, motivo), que junta avisos repetidos do mesmo sensor num alerta aberto; responder(id, acao), com as ações luz, sirene, vizinho, central, falso e encerrar; passar_o_tempo(), que desliga a sirene depois de sirene_max_s e lembra no máximo 3 vezes; limpar(), que apaga fotos e linhas mais velhas que guardar_dias. Só responder() pode ligar luz ou sirene. carregar() recusa qualquer resposta que não seja luz ou sirene e recusa "ligar" sem "desligar". Os comandos são listas, sem shell. Crie tests/test_casa.py com relógio falso e um teste que passa 500 segundos depois de um alerta e confere que luz e sirene continuam desligadas.
```

O arquivo pronto é o [casa.py](casa.py); o trecho que importa é a função `responder`.

Conferência: `python3 -m unittest tests.test_casa.Regras tests.test_casa.Config` → `OK`

### Passo 3: a rede, com duas chaves
🤖 Claude Code ou Codex · Objetivo: quem entrega o aviso não consegue responder.

```text
Acrescente ao casa.py um servidor http.server. Gere duas chaves em saida/chaves.json com permissão 600: a do sensor só cria alerta em /sensor/<nome>; a do celular abre /, /estado, /foto/<id> e POST /responder. Compare as chaves com secrets.compare_digest. GET em /responder nunca liga nada. Por padrão escute só em 127.0.0.1; a opção --rede abre para o Wi-Fi. A opção --testar SENSOR cria um alerta no programa que já está rodando. Foto: só JPEG de até 3 MB. Teste cada recusa.
```

Conferência: `python3 -m unittest tests.test_casa.Rede` → `OK`

### Passo 4: a página do celular
🤖 Claude Code ou Codex · Objetivo: ver e decidir com um toque.

```text
Crie celular.html, sem biblioteca externa: a cada 1,5 s lê /estado e mostra os alertas com lugar, hora e foto. Botões: luz, sirene (pede confirmação para ligar), avisar vizinho, avisar central, ligar 190, alarme falso e resolvido. Escreva os textos com textContent, nunca innerHTML. Diga "simulado" quando não houver aparelho configurado. Avise que a página precisa ficar aberta para tocar o som.
```

Conferência, em dois terminais:

```bash
python3 casa.py                   # terminal 1: abra no navegador o endereço que aparecer
python3 casa.py --testar portao   # terminal 2
```

Saída esperada no terminal 2: `{"alerta": <número>, "vezes": 1}`, e o alerta "Portão da frente" aparece na página.

### Passo 5: a câmera (opcional)
🤖 Claude Code ou Codex · Objetivo: usar a webcam como sensor.

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install opencv-python-headless
```

```text
Crie camera.py com OpenCV: compara cada quadro com a média recente, só dentro da --area (0 a 1), e avisa quando pelo menos 2% da área muda por 5 quadros seguidos. Envia a foto em JPEG para /sensor/<nome> com a chave do sensor e espera 20 s entre envios. Não reconheça pessoas nem rostos. Teste: cena parada não avisa, alguém atravessando avisa, um piscar de luz não avisa, movimento fora da área não avisa.
```

Conferência: `python3 -m unittest tests.test_casa` → `Ran 18 tests` e `OK`

### Passo 6: o simulador
🤖 Claude Code ou Codex · Objetivo: treinar a decisão antes de ligar qualquer coisa.

```text
Crie simulador/index.html, um arquivo só: a casa vista de cima, um celular ao lado e quatro situações inventadas (gato, entrega, alguém da família, alguém pulando o muro). O celular mostra só "movimento detectado" até a pessoa tocar em "Ver a câmera". Tocar a sirene sem olhar é decisão ruim; na invasão, a boa decisão é ligar 190. Deixe escrito que é simulação.
```

Conferência: abra o arquivo, escolha a situação 1, toque em "Ver a câmera" e em "Está tudo bem, encerrar" → "Boa decisão."

### Passo 7: ligar de verdade
🧠 você · Objetivo: começar devagar.

1. Marque o [CUIDADOS.md](CUIDADOS.md).
2. `cp casa.exemplo.json casa.json` e troque nomes, telefones e prazos.
3. `python3 casa.py --rede` e abra o endereço no celular, no mesmo Wi-Fi.
4. Fique uma semana só com avisos. Depois, se quiser, escreva os comandos `ligar` e `desligar` da sua luz e da sua sirene.

## 5. Deixar rodando e parar

O programa roda enquanto o terminal está aberto; `Ctrl+C` para e desliga o que estiver ligado. O que aconteceu fica em
`saida/registro.csv`. Para saber se está no ar, abra a página: "Tudo calmo. Olhando agora." A limpeza roda ao abrir e a
cada hora, ou com `python3 casa.py --limpar`.

## 6. Quando der errado

| O que aparece | O que fazer |
|---|---|
| "o programa não está rodando" | abra o `casa.py` em outro terminal, na mesma pasta |
| "Abra o endereço completo, com a chave" | copie o endereço inteiro do terminal, até o fim |
| o celular não abre a página | use `--rede` e confira se os dois estão no mesmo Wi-Fi |
| "Address already in use" | outro programa usa a porta; troque `porta` no `casa.json` |
| a câmera avisa sem motivo | diminua a `--area` ou aumente `--fracao` para 0.05 |

## 7. Próximos passos

- Trocar o sensor: qualquer aparelho que abra um endereço da rede serve.
- Usar regras mais finas, como linha cruzada, com o [monitoramento-de-video](https://github.com/inematds/monitoramento-de-video).
- Adaptar para outro aviso: freezer aberto, caixa-d'água, porta da oficina.
