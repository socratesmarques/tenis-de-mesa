# Raio-X do Rali

Registre suas partidas, envie o vídeo e veja o jogo com placar, trajetória da bola e onde ela quicou.

## Como usar

1. Instale o Python 3.10 ou mais novo (python.org).
2. Windows: dois cliques em **iniciar.bat**. Mac e Linux: `./iniciar.sh`.
3. Crie a primeira conta. Ela é a dona do sistema: só ela faz convites, e as outras contas só entram com um.
4. **Nova partida**: adversário, data e, se quiser, local e placar. Já vale para o histórico, a evolução e o confronto direto.
5. Na partida, solte o vídeo na mesa. Se a internet cair ou a página fechar, escolha o mesmo arquivo de novo: o envio
   continua de onde parou.
6. Em menos de um minuto o programa mostra onde achou a mesa. Arraste os cantos se precisar, confira se a linha laranja
   está embaixo da rede, toque em quem é você e diga quais sets o vídeo mostra.
7. A análise anda sozinha, menos a parte da bola, que usa a placa de vídeo de quem está com a página aberta. Se fechar,
   abra de novo: ela continua de onde parou.

A primeira vez demora: instala as bibliotecas e baixa o modelo da bola (46 MB).
Para usar pelo celular (mesmo Wi-Fi): `iniciar.bat --rede` ou `./iniciar.sh --rede`. Sem https o celular não libera a
placa de vídeo, então abra a página do vídeo no computador para a parte da bola.

Quem segue a bola é a placa de vídeo, de qualquer marca, usada pelo próprio navegador (Chrome ou Edge atualizados):
não precisa instalar nada para ela. Sem placa, o processador do servidor pode seguir a bola, mas leva de 1 a 2,5 segundos
por quadro; em vídeo longo o programa pergunta antes.

O que ainda é estimativa: a contagem de golpes e quiques e a separação dos pontos. Com outras mesas ao fundo, a bola
pode ser confundida. Quem fez o ponto ainda não é sugerido.

### Quanto demora
Medido em 22/12/2026 num i5-9400F com uma RX 6600, em 720p:

| Vídeo | Tempo da análise | Memória | Disco no pico |
|---|---|---|---|
| 13 s a 24 quadros/s | 1 min 42 s | 0,7 GB | 37 MB |
| 3 min a 24 quadros/s | 19 min | 0,7 GB | 490 MB |
| 8 s a 60 quadros/s | 2 min 7 s | 0,6 GB | 32 MB |

A placa segue de 6,4 a 6,7 quadros por segundo, então o que manda é o número de quadros: a 60 quadros/s demora 2,5 vezes
mais. **Estimativa, ainda não medida**, para uma partida de 25 min: 2 h 40 a 24 quadros/s e de 6 a 7 h a 60, com uns
4 GB livres no disco. Até isso melhorar, grave a 30 quadros/s e, se puder, um vídeo por set.

### Onde ficam as suas coisas
Tudo em `dados/`, que não vai para o repositório: o banco (`rali.sqlite3`), os vídeos, as fotos, as cópias de segurança e
os e-mails. Neste computador nenhum e-mail é enviado: a mensagem de recuperar a senha vira um arquivo em `dados/emails`.

- Cópia de segurança do banco: uma por dia de uso, ficam as 14 últimas em `dados/copias`. Para fazer uma agora:
  `python manage.py copia`. Os vídeos não entram na cópia.
- Para voltar uma cópia: feche o programa, apague `rali.sqlite3-wal` e `rali.sqlite3-shm` e ponha a cópia no lugar de `rali.sqlite3`.

### O programa antigo, sem contas
`python app.py` abre a página única de antes, com a correção de pontos à mão, o placar dentro do vídeo e o vídeo de cada
ponto. Ela guarda tudo em `saida/` e não conversa com as contas. Ainda serve como referência enquanto a correção de
pontos não chega ao sistema novo.

`python app.py --servidor` é o modo aberto dela: sem login, cada navegador vê só os próprios vídeos, apagados em 24 horas.

### Por dentro
- `manage.py abrir` prepara o banco e abre dois processos: o site e o trabalhador (`manage.py trabalhador`), que analisa
  um vídeo por vez. Se o computador desligar no meio, a análise continua de onde parou.
- `raiox/` tem a configuração e `jogo/` tem as telas, os modelos e os testes. A análise continua nos arquivos da raiz.
- **Cada pessoa só acessa o que é dela:** toda busca começa por `dono=request.user` e o que é de outra dá 404.
  `jogo/tests/test_acesso.py` percorre todas as rotas; uma rota nova que não entre nele faz o teste falhar.

### Testes
    python manage.py test jogo          (regras, contas e acesso: segundos)
    python teste_mesa.py                (câmera e rede)
    python teste_placar.py
    python teste_sistema.py             (ponta a ponta no sistema novo, com dados temporários)
    python teste_servidor.py            (ponta a ponta no app.py, que precisa estar aberto)

## Publicar num site
Ainda não está pronto para o público: faltam o banco do servidor, o envio de e-mail, a cópia fora da máquina e a revisão
do texto de privacidade. O servidor **não precisa de placa de vídeo**.

- Os valores do site vêm de variáveis de ambiente: `RALI_ENDERECO` (https), `RALI_CHAVE`, `RALI_DADOS`, `RALI_LIMITE_GB` e
  `RALI_EMAIL_SERVIDOR`, `_USUARIO`, `_SENHA` e `_REMETENTE`.
- Sem https o navegador não libera a placa.
- No Linux, instale antes o PyTorch só de processador, bem menor:
  `pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu`
- **Licença:** os jogadores são achados com o Ultralytics YOLO, que é AGPL-3.0. Num site aberto, ela pede que você
  ofereça o código aos visitantes ou tenha a licença comercial deles.

As seções abaixo explicam as etapas por dentro, para quem quiser rodar uma de cada vez.

## Antes de gravar
Celular deitado, no tripé, de lado e alinhado com a rede, a 1,5-2 m de altura.
1080p, som ligado, 60 fps para mais precisão ou 30 para a análise sair na metade do tempo, mesa e jogadores inteiros no quadro.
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
