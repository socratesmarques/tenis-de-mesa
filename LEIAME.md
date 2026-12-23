# Rastreador de tênis de mesa (parte 1)

## Como usar

1. Instale o Python 3.10 ou mais novo (python.org).
2. Windows: dois cliques em **iniciar.bat**. Mac e Linux: `./iniciar.sh`.
3. No navegador, escolha o formato e solte o vídeo (um ponto só ou uma partida inteira). Ele começa sozinho.
4. Se vierem vários pontos, a página mostra cada um. Desmarque os que não quer, diga quem fez
   cada ponto (o placar anda sozinho) e clique em **Gerar de novo**.
5. Se ele juntar, perder ou inventar pontos, abra **Marque na mão** e marque começo e fim de cada um.

6. Nomes, placar e quem saca também dão para corrigir depois de pronto, no mesmo lugar. Com quem saca
   o primeiro ponto e quem fez cada um, a bolinha do saque troca de jogador sozinha.
7. **Estatísticas** mostra pontos, golpes e onde caíram as bolas de cada jogador, com planilha para baixar.
   Cada ponto também pode ser baixado sozinho.

A primeira vez demora: instala as bibliotecas e baixa o modelo da bola (46 MB).
A mesa, o tipo de câmera e os cortes são automáticos. Se a mesa não for achada, a página
pede um toque nos 4 cantos. Nomes e placar são opcionais.
Para usar pelo celular (mesmo Wi-Fi): `iniciar.bat --rede` ou `./iniciar.sh --rede`.

Pelo terminal: `python rastrear.py jogo.mp4` (veja `python rastrear.py --help`).

Quem segue a bola é a placa de vídeo, de qualquer marca, usada pelo próprio navegador (Chrome ou Edge atualizados):
não precisa instalar nada para ela. Deixe a página aberta nessa etapa. O resto usa só o processador.
Sem placa, ou pelo celular no `--rede`, o processador segue a bola: 1 a 2,5 segundos por quadro num computador comum.

Formatos: vertical 9:16, horizontal 16:9, tela cheia 16:9 (placar por cima do jogo) e quadrado. Dá para trocar depois
de pronto sem analisar o vídeo de novo. No terminal: `--formato horizontal`.

Limites: os pontos são separados quando a bola some por mais de 1 s ou a câmera muda, então pode
juntar, perder ou inventar algum (dá para corrigir na mão); quem fez o ponto não é adivinhado.

## Publicar num site
`python app.py --servidor` abre o programa para várias pessoas. O servidor **não precisa de placa de vídeo**: cada
visitante segue a bola no próprio navegador, e o processador do servidor faz o resto, um vídeo por vez.

- Coloque atrás de um endereço **https** (Caddy ou nginx, por exemplo). Sem https o navegador não libera a placa.
- Cada pessoa vê só os vídeos que enviou. Quem tiver o endereço interno de um vídeo consegue abri-lo.
- Os vídeos são apagados 24 horas depois do envio (`--horas`), e o limite é 500 MB por vídeo (`--limite-mb`).
- No Linux, instale antes o PyTorch só de processador, bem menor:
  `pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu`
- **Licença:** os jogadores são achados com o Ultralytics YOLO, que é AGPL-3.0. Num site aberto, ela pede que você
  ofereça o código aos visitantes ou tenha a licença comercial deles.

As seções abaixo explicam as etapas por dentro, para quem quiser rodar uma de cada vez.

## Antes de gravar
Celular deitado, no tripé, de lado e alinhado com a rede, a 1,5-2 m de altura.
1080p, 60 ou 120 fps, som ligado, mesa e jogadores inteiros no quadro.
Sem roupa branca (com bola branca) e sem espelhos.

## Instalar (uma vez)
Precisa de Python 3. O ffmpeg é opcional (serve para conferir o áudio e cortar o vídeo).

    python -m venv .venv
    source .venv/bin/activate        (Windows: .venv\Scripts\activate)
    pip install -r requirements.txt

## Usar
Coloque o vídeo aqui como game.mp4.

    python verificar.py game.mp4
    ffmpeg -ss 00:01:00 -i game.mp4 -t 20 clip.mp4     (troque o horário por um com rali)
    python mesa.py clip.mp4
    python jogadores.py clip.mp4
    python bola.py clip.mp4            (bola laranja: --cor laranja)

Abra bola_teste.mp4 (câmera lenta) e veja se o rastro segue a bola.

Ao trocar de vídeo, apague mesa.json e jogadores.json e rode os passos de novo.

## Falta
Achar os pontos pelo som e dizer sozinho quem fez cada um.

## Câmera atrás de um jogador
Use "python mesa.py clip.mp4 --fundo". Os jogadores passam a ser PERTO e LONGE.

## Vídeo de TV ou gravação de tela (câmera se mexe, quadros repetidos)
Guarde o original com outro nome e rode antes de tudo:

    python estabilizar.py original.mp4 clip.mp4
    python mesa.py clip.mp4 --fundo
    python jogadores.py clip.mp4
    python bola.py clip.mp4 --parado

## Modelo de IA para a bola (recomendado, no lugar do bola.py)
Baixe checkpoints/balltrack_best.pth (46,6 MB) de
https://huggingface.co/linfeng302/RacketVision-Models e coloque nesta pasta.
Depois de estabilizar.py e mesa.py:

    python tracknet.py clip.mp4

SHA-256 do arquivo testado:
00d707b9db7a49561c411e4765956e79bcd7c7e20c7a0a535073440b3e972342
Sem placa de vídeo é lento: cerca de 1 segundo por quadro em 2 núcleos.

## Montar o vídeo
Copie partida-exemplo.json como partida.json, ajuste nomes e placar e rode (batidas e quiques são automáticos;
para corrigir, coloque "quiques" ou "batidas" no partida.json; "python eventos.py" mostra o que achou):

    python video.py clip.mp4 --vencedor longe

(--vencedor perto ou longe; sem ele, mostra o placar antes do ponto.) Requer o pillow, que já vem com o ultralytics.

## Créditos
tracknet.py segue a arquitetura TrackNetV3 do projeto RacketVision (https://github.com/OrcustD/RacketVision, licença MIT). Os pesos não fazem parte deste repositório.
O navegador usa o onnxruntime-web, da Microsoft (licença MIT), baixado na primeira vez.
Letras: Barlow Condensed, de Jeremy Tribby (licença OFL, em fontes/OFL.txt).
