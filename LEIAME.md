# Rastreador de tênis de mesa (parte 1)

## Jeito mais fácil (janela)

    python interface.py

Escolha o vídeo, preencha nomes e placar e clique em Processar.
No Linux pode ser preciso instalar o pacote python3-tk.

## Pelo terminal (um comando)

    python rastrear.py jogo.mp4 --fundo        (câmera atrás de um jogador; sem --fundo, de lado)
    python rastrear.py jogo.mp4 --fundo --tv   (transmissão ou gravação de tela)

Na primeira vez abre a janela para clicar na mesa e pergunta nomes e placar.
O resultado fica em saida/<nome do vídeo>/vertical.mp4. Para o placar final, acrescente
--vencedor perto|longe|esquerda|direita. Para começar do zero, --refazer.
Para usar o modelo de IA, deixe balltrack_best.pth na pasta do projeto (veja abaixo).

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
Achar os pontos pelo som, placar e vídeo vertical.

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

## Vídeo vertical
Copie partida-exemplo.json como partida.json, ajuste nomes e placar e rode (batidas e quiques são automáticos;
para corrigir, coloque "quiques" ou "batidas" no partida.json; "python eventos.py" mostra o que achou):

    python video.py clip.mp4 --vencedor longe

(--vencedor perto ou longe; sem ele, mostra o placar antes do ponto.) Requer o pillow, que já vem com o ultralytics.

## Créditos
tracknet.py segue a arquitetura TrackNetV3 do projeto RacketVision (https://github.com/OrcustD/RacketVision, licença MIT). Os pesos não fazem parte deste repositório.
