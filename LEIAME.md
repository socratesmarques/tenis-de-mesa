# AI Table Tennis

Registre suas partidas, envie o vídeo e veja onde você perde e ganha pontos: um mapa de calor na mesa, as situações que
mais custam pontos, o vídeo de cada um deles, qual saque seu rende mais e um treino por semana para o seu ponto fraco.

## Como usar

1. Instale o Python 3.10 ou mais novo (python.org).
2. Windows: dois cliques em **iniciar.bat**. Mac e Linux: `./iniciar.sh`.
3. Crie a primeira conta. Ela é a dona do sistema: só ela faz convites, e as outras contas só entram com um.
4. **Nova partida**: adversário, data e, se quiser, local e placar. Já vale para o histórico, a evolução e o confronto direto.
5. Na partida, solte o vídeo na mesa. Se a internet cair ou a página fechar, escolha o mesmo arquivo de novo: o envio
   continua de onde parou, depois de conferir que o começo do arquivo é o mesmo. Se for outro com o mesmo nome e tamanho, começa outro envio.
6. Em cerca de um minuto o programa mostra onde achou a mesa, mesmo que ela não apareça no começo do vídeo. Dê o play para
   passar por vários momentos do jogo com as linhas por cima. Arraste os cantos se precisar, confira se a linha dourada
   está embaixo da rede, toque em quem é você e diga quais sets o vídeo mostra.
7. A análise anda sozinha, menos a parte da bola, que usa a placa de vídeo de quem está com a página aberta. Se fechar,
   abra de novo: ela continua de onde parou. Enquanto espera, você vê o que está sendo feito: a imagem que está sendo lida,
   a bola sendo seguida, os jogadores achados e o vídeo final tomando forma.
8. **Conferir os pontos**: cada ponto aparece com o vídeo e um palpite de quem ganhou e como terminou. Um toque confirma
   ou corrige. Dá para tocar na mesa e dizer onde a bola caiu, tirar o que não foi ponto, marcar o começo de um set e
   recortar um ponto que a análise não achou, mesmo quando ela não achou nenhum. Também dá para dizer quem sacou; "Usar detecção" volta ao que a imagem mostrou.
   Se você troca quem ganhou, a marca de onde a bola caiu sai da conta, porque era do outro lado da mesa; se destrocar, ela volta.
   Se as roupas forem diferentes, o programa vê sozinho quando os dois trocam de lado e propõe em quantos sets o vídeo se divide.
   Mudar o placar da partida ou os sets do vídeo refaz a conta dos pontos na hora, e a página avisa se o vídeo montado ficou velho. No computador, dá para fazer tudo pelo teclado: Enter confirma o palpite e passa
   ao próximo, 1 e 2 dizem de quem foi, R, F, N e W como terminou (a lista completa está na tela).
   **Revisar pontos suspeitos** leva direto aos que mais precisam do seu olho, e cada um diz por quê: a ordem dos saques, o placar que você
   informou, a troca de lado, um palpite fraco. Há filtros, sugestões de um toque, **Unir** (o rali veio em dois pedaços), **Dividir** (dois pontos num
   trecho só) e **Desfazer**, que volta até 50 toques. Nada muda sem você tocar. O que a análise deixou fora da conta também está ali, com o motivo,
   e um toque devolve. Na página do vídeo, **Qualidade da análise** separa o acerto comprovado, que só conta o que você conferiu, da confiança estimada.
9. **Mapa**: onde a última bola caiu nos pontos perdidos e ganhos, com filtros por adversário, período, saque ou recepção
   e set. Escolha o desenho (bolas, bolinhas ou manchas) e toque numa zona para ver os vídeos daqueles pontos. Ao lado, as 3 situações que mais custam pontos.
10. **Saque** (dentro do Mapa): cada saque seu no lugar em que quicou na mesa do adversário, com os pontos que ele rendeu. A lista vai do
    que mais rende ao que menos rende, e um toque abre os vídeos. Os filtros por adversário, período, partida e set valem aqui também.
11. **Momentos** (dentro do Mapa): em que hora você ganha mais. Os pontos entram pelo número de golpes (decididos no saque, curtos ou
    longos) e pela altura do set (começo, meio ou reta final), com os mesmos filtros. Um toque abre os vídeos.
12. **Relatório da partida** (na página da partida) e **Como jogar** (na página do adversário): o que se destacou, os dois lado a lado, como foi
    cada set e os vídeos que valem a pena rever. Em "Como jogar" entram todas as partidas contra aquela pessoa: onde jogar a bola, o que proteger,
    o saque e a hora do jogo. Só aparece o que não cabe no acaso; o resto fica em "ainda sem resposta".
13. **Treino**: o lugar em que você mais perdeu pontos nos últimos 3 meses, com um exercício para fazer com parceiro ou sozinho. Dá para
    escolher outro lugar na mesa. Comece a semana, marque os dias em que treinou (a sugestão é 3) e, nas partidas seguintes em
    vídeo, a tela mostra quantos pontos em cada 100 você perdia ali e quantos perde agora.
14. **Raquete**: monte a sua em 3D, veja como ela joga e ache trocas. A tela de explorar
    abre no estilo que você pôs no perfil. **Guardar como a minha raquete** deixa a montagem na sua conta; só você vê.
15. **O vídeo do jogo**: abertura com os nomes e só os pontos (sem o tempo parado), com a câmera perto dos jogadores, a mesa em 3D e a
    um velocímetro que acompanha a bola o tempo todo. Os maiores ralis passam de novo em câmera lenta logo depois do ponto (um num vídeo curto, até três
    numa partida inteira), e no fim vem um resumo com os números dos dois e o mapa dos quiques. Tem efeitos sonoros junto com o som do jogo.
    A velocidade é uma estimativa pela imagem: quando a medida não é boa, o número fica apagado. O resumo também sai como imagem. O placar entra no vídeo depois que você
    confere todos os pontos: com palpite no meio, ele sairia errado. Vai em 4 formatos: vertical, 16:9, tela cheia e quadrado.
    Nada é publicado: quem manda para alguém é você, e o nome do adversário vai junto.
16. **Baixar os meus dados** (no perfil): um .zip com tudo o que é seu, menos os vídeos: um arquivo para programas lerem e duas planilhas,
    das partidas e dos pontos, que abrem no Excel.

A primeira vez demora: instala as bibliotecas e baixa o modelo da bola (46 MB).
Para usar pelo celular (mesmo Wi-Fi): `iniciar.bat --rede` ou `./iniciar.sh --rede`. Sem https o celular não libera a
placa de vídeo, então abra a página do vídeo no computador para a parte da bola.

Para alguém de longe abrir o site: deixe o **iniciar.bat** aberto e dê dois cliques em **link.bat**. Ele usa o cloudflared, da Cloudflare,
e mostra um endereço https que vale enquanto a janela estiver aberta (da próxima vez, é outro). Quem tem o link vê a página inicial, com o
vídeo de fundo; para entrar, só com convite, feito por você em `/convites/` desse mesmo endereço. Você pode continuar no seu endereço de sempre.

Quem segue a bola é a placa de vídeo, de qualquer marca, usada pelo próprio navegador (Chrome ou Edge atualizados):
não precisa instalar nada para ela. Sem placa, o processador do servidor pode seguir a bola, mas leva de 1 a 2,5 segundos
por quadro; em vídeo longo o programa pergunta antes.

### Medido numa partida de celular
Uma partida inteira de 5 sets, de 30 minutos, com a câmera de lado e a placa do juiz à vista: ela diz quem fez cada um dos 91 pontos.

| | Antes | Agora |
|---|---|---|
| Trechos separados (os pontos eram 91) | 121 | 103 |
| De que lado cada um estava | 41 de 85 | 85 de 85 |
| Quem ganhou o ponto, quando há palpite | 45 de 80 | 73 de 80 |

Entram os 85 pontos em que dá para ligar o trecho à placa sem dúvida. Antes, sem saber que o vídeo tinha 5 sets, o programa trocava as pessoas a
cada mudança de lado (`trocas.py` agora vê isso pela roupa). Os outros 18 trechos tirados eram a bola devolvida a quem ia sacar. E 5 pontos trocaram de
dono quando o programa passou a ver que a bola parou na rede: a mesa deixa a bola seguir em frente, a rede não. Os limites dessas regras
saíram desta mesma partida, então o ganho em outra pode ser menor; na partida de TV, que ficou de fora do ajuste, nada mudou. O vídeo e o gabarito
não estão no repositório.

**Depois, com a ordem dos saques (`regras.py`)**, na mesma partida e com duas ligações erradas do gabarito corrigidas nas imagens (a mesma régua para as duas colunas):

| | Antes | Agora |
|---|---|---|
| Trechos separados (os pontos eram 91) | 103 | 92 |
| Precisão, revocação e F1 | 82,5%, 93,4% e 87,6% | 93,5%, 94,5% e 94,0% |
| Trechos a mais e pontos perdidos | 18 e 6 | 6 e 5 |
| Quem sacou, quando há palpite | 81 de 81 | 82 de 82 |
| Quem ganhou, quando há palpite | 74 de 80 | 75 de 81 |

As regras foram pensadas olhando esta partida. **Fora dela**: em 288 pontos simulados que só entraram na medida final, com bola devolvida entre os pontos,
o F1 foi de 83,3% para 88,4%; na partida de TV **nada mudou** (precisão 82,0%, revocação 93,2%), porque lá a ordem dos saques bate em 81% e o
programa só confia nela a partir de 85%. A revisão pôs 26 dos 92 pontos na fila de suspeitos, e neles estavam 9 dos 17 que tinham erro: ajuda, mas
**quem quer tudo certo ainda precisa conferir todos**.

O que foi tentado e não ajudou: deixar a bola sumir por mais ou menos tempo atrás do jogador (de 0,25 a 0,7 s, o resultado é o mesmo) e contar como
ponto um saque sozinho que para na rede (4 achados na partida, nenhum era um ponto perdido). Um saque direto na rede continua podendo escapar.

### O que é medido e o que é palpite
A tela sempre separa o que você conferiu (cheio) do que é palpite (contorno), e diz o grau de certeza. Abaixo de um
mínimo de certeza, o sistema não arrisca e pergunta. Com menos de 12 pontos no filtro, o mapa avisa que não dá para
concluir; e avisa também quando a diferença entre as zonas pode ser acaso. Forehand e backhand são estimativa: contam a
mão do perfil e o lado em que a bola caiu.

Taxa de acerto de cada detecção, medida em 128 pontos simulados que não foram usados para ajustar nada (4 posições de
câmera, 24, 30 e 60 quadros/s, com tremor, sumiços e bolas de outras mesas):

| Detecção | Acerto |
|---|---|
| Separar os pontos | 128 de 128 |
| Quem perdeu o ponto | 118 de 128 (92%); com certeza alta, 78 de 79 |
| Como terminou (rede, fora, não alcançou) | 99 de 128 (77%) |

Onde o saque cai, medido à parte: 30 saques simulados, cada um visto por 4 câmeras. Das 120 vistas, a imagem mostrou o lugar em 117 e a
zona da mesa saiu certa em 103 (88%). O lado saiu certo em 116; o que mais se confunde é curto, médio e longo. Metade dos 14 erros foi
por poucos centímetros, em bola na divisa entre duas zonas; na outra metade o quique foi visto de 10 a 95 cm longe do lugar.

**Onde o saque começa.** A bola na mão e a bola jogada para o alto também parecem quicar, e às vezes passavam por saque. Agora a análise
procura primeiro essa subida e descida e só começa o ponto na raquetada. Em 240 saques simulados, quem sacou saiu certo em quase todos, a
raquetada saiu adiantada em nenhum (antes, em 1 de cada 10) e atrasada em 1 de cada 20. Ainda erra quando a bola some na subida e só
aparece caindo. O saque não conta como golpe, nem no vídeo nem no site. Vídeo analisado antes disso é separado de novo quando a pessoa
gera o vídeo outra vez, sem perder o que ela conferiu.

**Saque.** Só fala em "melhor saque" com 12 saques ou mais e quando a diferença para os outros não cabe no acaso. Saque com menos de 3
vezes fica fora da lista.

**Momentos.** O tamanho do ponto é o número de golpes depois do saque: até 1, decidido no saque; de 2 a 4, curto; 5 ou mais, longo. Se a imagem
não mostrou o saque, não dá para saber quantos golpes houve, e o ponto só entra na conta da altura do set. São até 6 momentos comparados
ao mesmo tempo, e por isso a conta é até 6 vezes mais exigente antes de dizer que um se destaca: em 48 mil jogadores inventados que ganham
igual em todos, ela apontou um à toa em 4% no pior caso. O placar de cada ponto conta também os palpites: quanto
mais pontos conferidos, mais certo ele fica.

**Relatório.** A história de um set ("você virou: perdia de 3 a 7") só aparece quando todos os pontos dele estão no vídeo, com dono, e a soma
bate com o placar que você informou. Virada é sair de 3 pontos ou mais atrás. A tabela dos dois conta só os pontos em vídeo, com os palpites.

**Treino.** Conta os pontos perdidos naquele lugar sobre todos os pontos jogados, antes e depois do dia em que o treino começou, e precisa
de 24 pontos de cada lado. Só diz "Melhorou" quando a diferença não cabe no acaso: em 90 mil jogadores inventados que não mudaram
nada, isso saiu à toa em 4% no pior caso. O preço é demorar a perceber: com 150 pontos antes e 80 depois, um ponto fraco que caiu
para menos da metade só é notado em 1 de cada 5 vezes; com 300 e 300, em 7 de cada 10. Adversário mais fraco também faz o número cair,
e isso a conta não separa. Os exercícios são comuns de treino e não foram revistos por um treinador.

Em vídeo de verdade só há 2 amostras curtas marcadas à mão, de 1 ponto cada (`exemplos/`): a bola ficou certa em 239 de
241 e em 119 de 119 quadros, e golpes, quem sacou, quem perdeu e como terminou saíram certos. Repetindo uma
delas 14 vezes num vídeo só, pelo caminho completo, os 14 pontos saíram com os 18 golpes, quem perdeu e como terminou
certos; quem sacou, em 8, e nos outros 6 o sistema disse que não viu. Essas amostras também
serviram para ajustar o método, então não valem como taxa de acerto.

**Num jogo de verdade.** Medido em 24/12/2026 nos melhores momentos de TV de Calderano x Robles (Paris 2024), que não foram usados para
ajustar nada. O placar da transmissão diz quem sacou e quem ganhou:

| Detecção | Acerto |
|---|---|
| Achar os pontos | 40 de 44 |
| Quem perdeu o ponto | 25 de 31 (81%); com certeza alta, 10 de 10 |
| Quem sacou, quando arrisca | 25 de 33 (76%) |

Refeita do zero, com o vídeo preparado de novo, a análise deu 41 de 44, 24 de 32 (7 de 7 com certeza alta) e 25 de 31: um ou dois pontos para lá ou para cá são
normais. É um jogo só, de profissionais, com a câmera atrás da mesa: ali o jogador da frente esconde a bola, e com o celular de lado deve ser mais fácil,
mas isso só foi medido em uma partida (abaixo). `python teste_partida.py --lista` mostra ponto por ponto. No seu jogo, a taxa aparece sozinha conforme
você confere os pontos: a página do mapa mostra quantos palpites estavam certos. Em vídeo de melhores momentos faltam pontos, e por isso o set
e o placar que o sistema conta saem errados: marque à mão onde cada set começa.

O que ele ainda não vê: saque direto na rede (marque à mão) e a diferença entre "winner" e "não alcançou".

### Quanto demora
Medido em 23/12/2026 num i5-9400F com uma RX 6600, do envio ao vídeo pronto, pelo site. Vídeo de 3 min a 24 quadros/s, em
720p, com 14 pontos:

| Etapa | No começo | Antes | Agora |
|---|---|---|---|
| Preparar o vídeo | 4 min 19 s | 1 min 56 s | 1 min 12 s |
| Seguir a bola, na placa, e procurar os jogadores ao mesmo tempo | 12 min 45 s | 9 min 20 s | 3 min 7 s |
| Separar os pontos | 21 s | 18 s | 17 s |
| Montar o vídeo | 7 min 37 s | 1 min 53 s | 1 min 43 s |
| Recortar os pontos | 29 s | 29 s | 17 s |
| **Tudo** | **perto de 26 min** | **perto de 14 min** | **6 min 38 s** |

As duas primeiras colunas somam etapas medidas uma a uma; a última é uma análise inteira, do começo ao fim. Usa cerca de 0,7 GB
de memória e 0,5 GB de disco no pico. Numa partida simulada de 15 min a 60 quadros/s, separar os 130 pontos levou 5 min e meio.

Em 30/12/2026, na partida de 30 minutos, separar os pontos caiu de 102 para 61 segundos, com o arquivo igual byte a byte e perto de 390 MB de memória.
Num trecho de 2 minutos em AV1, preparar leva 107 s e achar os jogadores 37 s: juntos usam 4,3 dos 6 núcleos e 0,9 GB. Pedir à placa de vídeo para abrir o AV1
foi testado e descartado: a imagem saiu diferente e o tempo não caiu.

Em 31/12/2026, vídeo AV1 passou a ser aberto com o `dav1d` (biblioteca `av`, livre), porque o ffmpeg que vem junto só tem o decodificador lento. No mesmo
trecho de 2 minutos, preparar caiu de 441 para 359 segundos de processador (19% menos), com o clipe, os tempos e o vídeo da bola iguais byte a byte. O
relógio não foi comparado de forma justa: o computador estava ocupado com outros programas. H.264, HEVC, vídeo girado, maior que 1920 ou de 10 bits seguem pelo
ffmpeg, como antes, e sem a biblioteca `av` tudo segue por ele.

Vídeo de TV demora mais para preparar, porque a câmera anda e dá zoom. Num trecho de 90 s a 50 quadros/s, em 1080p, a preparação caiu de 1.017
para 345 segundos de processador (a soma dos núcleos), com o alinhamento um pouco mais certeiro. Vídeo que já chega em H.264, sem precisar girar nem diminuir,
não é mais gravado de novo antes de começar. Seguir a bola em metade dos quadros também foi testado, e descartado: achava 35 pontos em vez de 40. Pular os trechos em que a bola não corre
também: achava de 26 a 39.

Vídeo que precisa ser gravado de novo (outro formato, celular girado, câmera que treme, quadros repetidos) é convertido, alinhado e
diminuído para a bola numa passada só (`de_uma_vez`, no `estabilizar.py`). Se alguma escolha feita no começo não se confirma com o vídeo
inteiro, ele vai pelo caminho antigo, em passadas. Num minuto de um vídeo AV1 com metade dos quadros repetidos, os dois caminhos deram os
mesmos quadros e os mesmos 5 pontos.

O que manda é o número de quadros: a placa segue 31 por segundo sozinha e 24 enquanto o processador procura os jogadores. Em outra
placa o número muda. **Estimativa, ainda não medida**, para uma partida de 25 min: perto de 1 h a 24 quadros/s e de 2 h a 2 h 30 a
60, com uns 4 GB livres no disco. Se puder, grave a 30 quadros/s. A análise roda com prioridade baixa: se o computador estiver
ocupado com outros programas, ela espera a vez e pode demorar várias vezes mais.

Se a rede cair ou o site reiniciar no meio, a página espera e continua de onde parou.

### Onde ficam as suas coisas
Tudo em `dados/`, que não vai para o repositório: o banco (`rali.sqlite3`), os vídeos, as fotos, as cópias de segurança e
os e-mails. Neste computador nenhum e-mail é enviado: a mensagem de recuperar a senha vira um arquivo em `dados/emails`.

- Cópia de segurança do banco: uma por dia de uso, ficam as 14 últimas em `dados/copias`. Para fazer uma agora:
  `python manage.py copia`. Os vídeos não entram na cópia.
- O vídeo inteiro é apagado sozinho 30 dias depois do envio, e só se cada ponto já tiver o seu recorte. O vídeo resumido,
  os recortes e os números ficam até você apagar. Para mudar o prazo: `DIAS_DO_ORIGINAL` em `raiox/settings.py`.
- Para voltar uma cópia: feche o programa, apague `rali.sqlite3-wal` e `rali.sqlite3-shm` e ponha a cópia no lugar de `rali.sqlite3`.

### O vídeo da página inicial
A página inicial passa um rali de verdade no fundo, com a bola, os quiques e os golpes desenhados por cima. Escolha um
vídeo pronto pelo código que aparece no endereço da página dele (basta o começo):

    python manage.py vitrine 965147c7
    python manage.py vitrine --tirar

Ele pega o rali com mais golpes, desfoca quem não está jogando e guarda o trecho em `dados/vitrine`, fora do repositório.
Leva uns 4 minutos. Só aceita vídeo da conta que cuida do sistema. **Quem abre o site vê esse trecho sem entrar**, e os dois
jogadores aparecem nele: use só com o ok dos dois. O desfoque é automático e pode deixar escapar um pedaço de alguém por um
instante: assista ao trecho antes de abrir o site para outras pessoas. Se o vídeo original for apagado, o trecho some junto.
Sem vídeo escolhido, a página desenha o rali numa mesa, sem ninguém.

### O programa antigo, sem contas
`python app.py` abre a página única de antes, com a correção de pontos à mão, o placar dentro do vídeo e o vídeo de cada
ponto. Ela guarda tudo em `saida/` e não conversa com as contas.

`python app.py --servidor` é o modo aberto dela: sem login, cada navegador vê só os próprios vídeos, apagados em 24 horas.

### Por dentro
- `manage.py abrir` prepara o banco e abre dois processos: o site e o trabalhador (`manage.py trabalhador`), que analisa
  um vídeo por vez. Se o computador desligar no meio, a análise continua de onde parou. Se o trabalhador cair, o site abre outro; fechar
  o site, de qualquer jeito, fecha os dois e para a análise em curso.
- A faxina de hora em hora só apaga pastas de vídeos que a pessoa mandou apagar (os recados ficam em `dados/videos/a_apagar`). Pasta que apenas não está no banco
  fica onde está. Se a pasta de um vídeo sumiu, a página dele diz isso, e os pontos e as respostas continuam.
- Um vídeo que faz o programa falhar ganha uma segunda chance no fim da fila. Se falhar de novo, vira "Não deu certo" e os outros seguem.
- `raiox/` tem a configuração e `jogo/` tem as telas, os modelos e os testes. A análise continua nos arquivos da raiz.
- `olhar.py` é a primeira olhada: separa 24 momentos do vídeo inteiro, fica com os da câmera principal, acha a mesa e os
  jogadores. Só mostra a mesa como achada se houver linha branca nos 4 lados e a forma for a de uma mesa; senão, pergunta.
- `trajeto.py` descobre a câmera em metros pelos 4 cantos da mesa e escolhe a bola da mesa certa. `pontos.py` acha os
  quiques, separa os pontos e diz quem sacou e quem perdeu. `jogo/contagem.py` transforma isso nos pontos da partida, com
  set e lado; `jogo/mapa.py` faz as contas do mapa e escreve a frase que abre as telas. `jogo/saque.py` faz as do saque,
  `jogo/momentos.py` as do tamanho do ponto e da altura do set, `jogo/relatorio.py` junta tudo no relatório e no "como jogar", e `jogo/treino.py` tem os exercícios, a escolha do ponto fraco e a medida de quanto mudou.
- `regras.py` lê a partida pela ordem dos saques e diz que trecho sobra, onde falta ponto e que saque foi mal visto. O `pontos.py` só tira um trecho por
  ela se a ordem bate em 85% de pelo menos 10 saques, e nunca um rali com troca de bola. `jogo/duvidas.py` usa a mesma leitura para explicar as dúvidas.
- O que a análise tira fica no banco com `vale=False` e o motivo em `descarte`. `vale_dito` marca que a decisão foi da pessoa: a análise nova não muda mais. Unir e
  dividir criam pontos novos e guardam os antigos, que voltam com o Desfazer (`Correcao`: fica fora do "Baixar os meus dados", porque só repete o que já está nos pontos).
- `movimento.py` é **experimental**: distância da mesa, deslocamento e volta ao lugar, tirados das caixas que já existem, em um segundo por partida. As distâncias
  ainda não foram comparadas com medida de verdade. `python movimento.py --postura`, na pasta do vídeo, mede também joelho e tronco com o YOLO de pose
  (baixa 6 MB na primeira vez; 1 min 22 s na partida de 30 min). Comparado em 154 recortes: MediaPipe Pose, 26 ms de processador por jogador e achou 149;
  YOLO11n-pose a 256 pontos, 85 ms e achou os 154. Ficou o YOLO porque não pede biblioteca nova; se a postura passar a ser sempre medida, o MediaPipe é mais barato.
- `video.py` monta o vídeo e `arte.py` desenha a mesa, o placar, a abertura e o resumo, com as mesmas cores e o mesmo calor
  de `jogo/static/jogo/mesao.js`: mudou num, mude no outro. `som.py` põe o som do jogo nos pontos e os efeitos, todos feitos por conta
  (nenhum arquivo de fora), nos instantes que o `video.py` anotou.
- `velocidade.py` mede a bola em cada quadro, pelos voos entre a raquete e a mesa: cada quique marca um lugar certo, e a gravidade e o
  ar dizem o resto. O velocímetro sobe na raquetada, cai no quique e desce com o freio do ar. Sem medida boa ele vai de um voo ao outro
  com o número apagado, e zera quando a bola se perde. A última bola, que não cai na mesa, não tem medida. Em partidas simuladas, perto de 8
  em cada 10 quadros têm medida firme, com erro típico de meio km/h, e 9 em cada 10 deles erram menos de 5 km/h. **Ainda não foi comparada
  com um radar em jogo de verdade.** O resumo e a planilha usam a velocidade na saída da raquete, só dos golpes com margem de até 18%.
- Na montagem, cada quadro é desenhado sem depender do anterior, então um processo por núcleo monta um pedaço e no fim eles são colados
  sem gravar de novo. O resultado é o mesmo, bit a bit, de quem monta tudo de uma vez.
- O mapa de calor tem 3 desenhos da mesma conta: bolas, bolinhas e manchas. Quem escolhe é a pessoa, na tela do mapa; a escolha
  fica guardada no aparelho e vale para todas as mesas do site. Nos vídeos o calor é sempre em bolas.
- `estabilizar.py` tira o tremor da câmera. Com o celular apoiado, segue uns 190 cantos da imagem e mede o tremor de cada
  quadro. Se a câmera andou, parte do lugar em que ela estava no quadro anterior e mede o que falta na referência; só procura na imagem inteira quando
  isso não basta, e closes são descartados logo. Se o celular nem tremeu, o vídeo não é gravado de novo.
- `bola.js` segue a bola no navegador, com um de dois motores. O `placa.js` faz as contas direto na placa: os filtros 3x3 do
  modelo saem pelo método de Winograd, com 4 vezes menos multiplicações. Se ele não abrir, errar ou parar no meio, entra a
  biblioteca onnxruntime-web, de onde o vídeo estava. **Os dois passam por uma conta de resposta conhecida antes de começar.**
- `navegador.py` prepara o que os dois usam: o modelo com menos contas e a mesma resposta (`bola_leve.onnx`) e só os pesos dele
  (`bola_pesos.bin`). Trocou o modelo, mude o desenho da rede no começo do `placa.js`.
- `ao_vivo.py` guarda a imagem do momento (`agora.jpg`), que a página do vídeo mostra durante a análise. Só o dono vê, e ela é
  apagada no fim. Quem desenha a espera é `jogo/static/jogo/palco.js`.
- `jogadores.py` segue a mesma pessoa do começo ao fim, para o nome não pular para quem está assistindo. Quando o jogador sai
  da imagem, o nome some. O modelo também sabe desenhar a silhueta de cada um; aqui essa parte é pulada, porque só a
  caixa interessa e assim a busca leva um quinto a menos.
- `sem_wmi.py` evita uma falha do Python 3.12 no Windows que derrubava o programa com o computador ocupado.
- `jogo/raquete.py` mostra o montador dentro do site e confere o que chega antes de guardar no perfil. O programa é feito em `montador/`: mudou lá,
  rode `npm run pronto`, que refaz `raquete.js` e `raquete-busca.js`. Um teste avisa se o catálogo deles ficou velho.
- `jogo/levar.py` monta o "Baixar os meus dados". Um campo novo no banco entra sozinho; uma tabela nova precisa entrar em `juntar()`.
- **Cada pessoa só acessa o que é dela:** toda busca começa por `dono=request.user` e o que é de outra dá 404.
  `jogo/tests/test_acesso.py` percorre todas as rotas; uma rota nova que não entre nele faz o teste falhar.

### Testes
    python manage.py test jogo          (regras, contas e acesso: segundos)
    python teste_telas.py               (as telas num navegador de verdade, no computador e no celular; precisa do Node e do Edge ou Chrome)
    python teste_mesa.py                (câmera e rede)
    python teste_olhar.py               (acha a mesa num vídeo que começa sem ela)
    python teste_placar.py              (saque, placar e o nome que acompanha o jogador)
    python teste_pontos.py              (bola, golpes, quiques e pontos: 2 amostras reais e partidas simuladas)
    python teste_trocas.py              (a troca de lado pela cor da roupa: acha quando houve e não inventa)
    python teste_regras.py              (a ordem dos saques: acha o que sobra e o que falta, e não tira rali de verdade)
    python teste_movimento.py           (o movimento dos jogadores, com pessoas em lugares conhecidos)
    python teste_avaliar.py             (a régua que mede os pontos, em casos inventados; como cadastrar partidas: exemplos/AVALIAR.md)
    python teste_partida.py             (quanto acerta num jogo de verdade, com o placar da TV como gabarito)
    python teste_velocidade.py          (velocidade da bola, comparada com a verdadeira em partidas simuladas)
    python teste_som.py                 (efeitos e corte do som do jogo)
    python teste_video.py               (alinhamento, arrumação da tela, montagem em pedaços e modelo da bola: mais rápido, com o mesmo resultado)
    python teste_placa.py               (os dois motores da bola num navegador de verdade, e as falhas do primeiro; precisa de placa de vídeo)
    python teste_sistema.py             (ponta a ponta no sistema novo, com dados temporários)
    python teste_servidor.py            (ponta a ponta no app.py, que precisa estar aberto; com o site na 8000, abra o app.py
                                        com --porta 8013 e passe http://127.0.0.1:8013)

No GitHub, o `linux.yml` roda quase todos em cada envio, em qualquer ramo, junto com os do montador, e o `windows.yml` faz o caminho completo no
Windows quando algo entra na `main`. O `teste_placa.py` fica de fora, porque lá não há placa de vídeo.

## Publicar num site
Ainda não está pronto para o público: faltam o banco do servidor, o envio de e-mail, a cópia fora da máquina e a revisão
do texto de privacidade. O servidor **não precisa de placa de vídeo**.

- Os valores do site vêm de variáveis de ambiente: `RALI_ENDERECO` (https), `RALI_CHAVE`, `RALI_DADOS`, `RALI_LIMITE_GB` e
  `RALI_EMAIL_SERVIDOR`, `_USUARIO`, `_SENHA` e `_REMETENTE`.
- Sem https o navegador não libera a placa.
- No Linux, instale antes o PyTorch só de processador, bem menor:
  `pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu`
- **Licença:** os jogadores são achados com o Ultralytics YOLO, que é AGPL-3.0. Num site aberto, ela pede que você
  ofereça o código aos visitantes ou tenha a licença comercial deles, que não tem preço publicado (é por orçamento).
  Existe troca: o YOLOX-tiny, de licença livre (Apache 2.0). Medido em 180 quadros de 3 vídeos, os dois acharam os dois
  jogadores em todos e escolheram a mesma pessoa em 359 de 360 vezes; na que faltou, o YOLOX estava certo. Ele leva
  uns 130 ms por quadro no processador, contra 90 do atual. A troca ainda não foi feita.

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

    python video.py clip.mp4 --vencedores 2

(1 é quem está perto da câmera ou à esquerda e 2 é o outro; sem isso, mostra o placar antes do ponto.) Requer o pillow, que já vem com o ultralytics.

## Montador de raquete
A pasta `montador/` monta a raquete em 3D, mostra como ela joga e sugere trocas. Está no site, em Raquete, e também funciona sozinho, com dois
cliques em `montador/montador-de-raquete.html`. As contas, as fontes dos dados e os testes estão em `montador/README.md`.

## O desenho do site
Tudo está em `jogo/static/jogo/estilo.css`, com os valores no começo do arquivo. O montador segue o mesmo desenho em `montador/src/estilo.css`.
- **Fundo claro e cartões brancos** (`--fundo`, `--branco`), com um fio fino e uma sombra quase invisível. Conteúdo com até 1180 px.
- **Azul (`--acao`) é o que se toca.** Eu também sou o azul nos gráficos e nos placares; o adversário é o cinza (`--um` e `--dois`).
- **Azul-marinho (`.noite`) é a leitura do jogo:** o placar, a frase que resume e a mesa que a comprova. Uma ou duas por tela.
- **Dourado só em cima do escuro:** a ação principal ali e a linha pequena do título. Em qualquer fundo, dourado também é a bola.
- **Palpite nunca parece certeza:** tracejado ou só o contorno, sempre com o texto dizendo. Vitória e derrota têm cor e palavra.
- **Letras:** Manrope em tudo; Barlow Condensed nos títulos da página inicial e no placar em sets. Vêm do próprio site, sem buscar fora.
- **Ícones:** `icones.svg`, usados com `{% include "jogo/icone.html" with i="nome" %}`. A linha pequena em cima do título é `jogo/olho.html`.
- **Cantos:** 18 px nos cartões, 10 px nos botões, nas opções e nos campos.
- **Um cabeçalho de 76 px** com a marca, os lugares, a ação principal e o perfil. Até 1023 px, os lugares vão para o menu de dois traços, e a
  ação desce para uma barra com o nome do lugar.
- **As fotos** (`capa.webp`, `quadra.webp`) são ilustrações feitas por IA. Ficam só na página inicial, no acesso e na orientação de como gravar:
  partida de verdade mostra a própria imagem, ou diz que não tem vídeo.

## Créditos
tracknet.py segue a arquitetura TrackNetV3 do projeto RacketVision (https://github.com/OrcustD/RacketVision, licença MIT). Os pesos não fazem parte deste repositório.
O navegador usa o onnxruntime-web, da Microsoft (licença MIT), baixado pelo programa na primeira vez e usado quando o placa.js não serve.
As matrizes do método de Winograd no placa.js são as que o ncnn, da Tencent (licença BSD), documenta.
Letras dos vídeos: Barlow Condensed, de Jeremy Tribby (licença OFL, em fontes/OFL.txt). O site usa a
mesma letra na página inicial e a Manrope no resto, do Manrope Project (licença OFL, em fontes/OFL-Manrope.txt). Os ícones são do Lucide (licença
ISC, em fontes/LICENCA-Lucide.txt).
