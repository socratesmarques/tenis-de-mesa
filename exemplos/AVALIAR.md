# Medir a separação dos pontos

`python teste_partida.py --lista` mede a partida de TV de duas formas: a histórica, que segue igual para comparar com o que já foi medido, e a
um a um. `python avaliar.py arquivo.json.gz --lista` faz a um a um em qualquer partida cadastrada.

## A regra um a um

- Um trecho achado e um rali combinam quando pelo menos **metade do mais curto dos dois** está dentro do outro, em segundos do vídeo original.
- Cada trecho fica com no máximo um rali, e cada rali com no máximo um trecho, na ordem do tempo. Vale a ligação com mais pares e, entre iguais,
  a de maior sobreposição.
- **Precisão**: pares ÷ trechos achados. **Revocação**: pares ÷ ralis do gabarito. **F1**: a média harmônica das duas.
- **Partido**: um rali que combina com mais de um trecho. **Fundido**: um trecho que combina com mais de um rali.
- **Trecho sem rali** não é o mesmo que erro: o gabarito pode ter deixado passar um ponto, ou ser bola batida fora de jogo. Os tempos saem na
  lista para alguém olhar o vídeo.
- Quem sacou e quem perdeu são medidos só nos pares. Sai quantos palpites foram dados e em quantos pares o gabarito sabia a resposta.

A regra histórica é mais larga: aceita um terço de segundo em comum, com meio segundo de folga nas pontas, e junta vários trechos no mesmo rali.

## Cadastrar uma partida de celular

Só com autorização de quem aparece no vídeo; menor de idade, não. O arquivo guarda as manchas da bola, os cantos da mesa e os tempos: nenhuma
imagem e nenhum nome. Mesmo assim, **não ponha no repositório, que é público, sem que os dois jogadores saibam**.

1. Analise a partida **inteira** no site, com a câmera parada. Anote a pasta dela, em `dados/videos/`.
2. Assista ao vídeo original e escreva o gabarito **antes de olhar o que o programa achou**. É um CSV com ponto e vírgula:

       de;ate;saca;perdeu
       12,4;18,0;0;1
       25,1;27,9;1;

   `de`: a batida do saque. `ate`: quando a bola para de estar em jogo. Em segundos do vídeo original. `saca` e `perdeu`: 0 é a ponta perto da
   câmera (ou à esquerda), 1 é a do fundo (ou à direita), pelo lado em que a pessoa está **naquele ponto**. Vazio quando não dá para saber.
   Entram todos os pontos, também os saques errados.
3. `python avaliar.py --cadastrar dados/videos/PASTA gabarito.csv partida-1.json.gz --vista celular_lateral --autorizado "os dois, em 3/1/2027"`

A vista é `celular_lateral`, com a câmera de lado e alinhada com a rede, ou `celular_fundo`, atrás de uma das pontas. Os resultados saem
separados por vista e nunca viram uma média só: uma vista boa esconderia a ruim.

## Medir não é ajustar

A partida de TV fica reservada para medir. Se um limite do programa for mudado olhando para ela, o número deixa de ser honesto. Para ajustar,
use partidas que não estão na medição, e guarde outras que ninguém olhou.
