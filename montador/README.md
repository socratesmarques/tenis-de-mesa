# Montador de raquete

Monte uma raquete de tênis de mesa em 3D, veja como ela joga em nove atributos e ache combinações melhores para o seu jogo.
Roda inteiro no navegador: sem servidor, sem conta e sem internet.

**Para usar:** dois cliques em `montador-de-raquete.html`.

## O que ele faz

- **Refinar:** parte da sua raquete. Você diz o que falta (mais controle, mais efeito) e ele troca primeiro as borrachas na sua madeira, depois testa outras madeiras.
- **Explorar:** parte de um estilo, de DEF- a OFF++, mais o pegajoso. Não precisa ter raquete.
- **Raquete 3D:** gira, vira e abre as camadas. Pinos curtos, médios e longos aparecem de verdade.
- **Nove atributos** de cada lado, radar, peso montado, preço e a comparação com a escolha anterior.
- **Alvo:** arraste os pontos do radar ou as barras, e marque com a estrela o que importa mais.
- **Restrições:** marcas, preço máximo ou custo-benefício, borrachas iguais ou diferentes, tipo de borracha em cada lado.
- **Catálogo:** 41 madeiras e 76 borrachas, com busca, filtros, comparação de até três e a fonte de cada número. Mais 9 madeiras genéricas, para quem não sabe o modelo da sua.

## Para mexer no programa

    npm install
    npm run dev                 (abre em http://localhost:5180)
    npm test                    (fórmulas, dados e busca: uns 20 segundos)
    npm run test:navegador      (abre o arquivo pronto num Edge ou Chrome de verdade e confere tudo: meio minuto)
    npm run pronto              (refaz o montador-de-raquete.html e os dois arquivos do site: jogo/static/jogo/raquete.js e raquete-busca.js)

| Pasta | O que tem |
|---|---|
| `src/dados` | madeiras, borrachas, classes genéricas, câmbio e fontes, em JSON |
| `src/modelo/formulas.ts` | todas as contas, num módulo só |
| `src/busca` | a busca genética, os estilos, o porquê de cada sugestão e o trabalhador que roda fora da tela |
| `src/raquete3d` | as formas e a cena 3D |
| `src/telas` | as telas |
| `src/site.tsx`, `src/site.css`, `src/ambiente.ts` | o que só vale dentro do site do AI Table Tennis |
| `src/testes` | os testes |

## De onde vêm os dados

Os números foram lidos nas páginas dos fabricantes (Butterfly, Nittaku, Yasaka, Tibhar, Donic, Xiom, Andro, SpinLord e Stiga) em 23/12/2026.
Cada valor guarda `fonte`, que aponta para o endereço em `fontes.json`, ou `estimado`, com o motivo. De 677 valores, 577 têm fonte e
100 são estimados. Um teste falha se aparecer um valor sem uma das duas coisas. Na tela, ≈ quer dizer estimado ou convertido.

- **Preço:** o da loja ou do site oficial lá fora, convertido pelo câmbio do Banco Central de 23/12/2026. Sem frete nem imposto. Tibhar e Xiom não publicam preço: são estimativa.
- **Donic, Xiom e Andro** não dão nota de velocidade e efeito nas páginas lidas: essas notas são estimativa, pela família e pela dureza.
- **Peso da borracha cortada** é sempre estimativa: a área da madeira vezes a folha e a esponja, que pesa mais quanto mais dura.
- **Classe da madeira** (DEF, ALL, OFF) e "mais usadas" são leitura nossa.
- **Nada veio do RubberMetrics.** Ele serviu só para entender como um montador funciona; nome, visual, textos, fórmulas e dados são daqui.
- **Não há notas de jogadores.** O site de referência usa avaliações da comunidade; aqui não existe comunidade, e inventar seria pior.

## As fórmulas

São nossas, feitas para comparar uma montagem com outra. **Não são medida de laboratório.** Diferença de 2 ou 3 pontos não quer dizer nada.

**1. Uma régua só.** Cada marca dá notas na sua escala. Uma reta por marca leva todas para 0 a 100, ajustada para que borrachas que se
equivalem fiquem perto. A dureza vai para a escala ESN: a Nittaku publica a sua e a alemã lado a lado, sempre com 10 de diferença; Butterfly,
Shore A, Shore O e Asker C são aproximações, porque não há tabela oficial. A madeira vai para a escala de reação da Butterfly. Nota de
propaganda pesa 70%, e a construção (espessura, fibra, dureza da lâmina) pesa 30%. A conta da construção sozinha acerta a reação medida
pela Butterfly com erro médio menor que 0,6.

**2. A batida.** `bater` simula o choque a cada 4 milionésimos de segundo. De frente, três molas em série: borracha, bola e madeira. A
borracha endurece quando a esponja acaba. Na volta ela devolve menos do que recebeu, e perde mais quanto mais forte a batida. De lado, uma mola
segura a bola até o limite do atrito; daí ela escorrega. O atrito também muda com a velocidade, e a borracha pegajosa agarra mais na bola lenta.

**3. O que foi acertado com medição.** Um [estudo de 2026](https://arxiv.org/abs/2604.11349) filmou batidas em dez raquetes: o rebote das lisas cai uns
0,15 entre 2 e 12 m/s, e a anti rebate 0,53 com atrito de 0,21. O modelo dá queda perto de 0,1 e anti perto disso. O resto é escolha nossa.

**4. Os nove atributos** saem de quatro batidas (toque leve, topspin, raspada e batida forte), mais duas repetidas com efeito contrário e com mais força:

| Atributo | De onde sai |
|---|---|
| Velocidade | rebote na batida forte (65%) e no topspin (35%) |
| Efeito | giro na raspada (55%) e no topspin (45%) |
| Arco | ângulo de saída; quando o fabricante dá nota de arco, ela pesa 35% |
| Tempo de contato | milésimos de segundo no toque e no topspin |
| Tolerância | quanto o ângulo muda com efeito contrário e com mais força, e quanto a borracha pula no toque |
| Controle | toque que pula pouco, tolerância, tempo de contato e madeira mais lenta |
| Elasticidade | quanto a borracha afunda e devolve |
| Catapulta | rebote no toque leve |
| Nitidez | vibração da madeira, contato curto e esponja dura |

**5. A busca.** Algoritmo genético com três genes: madeira, borracha de forehand e borracha de backhand, cada uma com a sua esponja. O encaixe é a
distância até o alvo nos 18 números, com os destaques valendo três vezes mais. As melhores passam direto, as outras se cruzam e mudam; repetidas
perdem pontos, e gente nova entra quando tudo fica parecido. No fim, um retoque testa cada peça uma a uma. No nível profundo, quatro
populações separadas se juntam no final. Um teste compara com a melhor resposta possível, achada olhando todas as combinações: a diferença
fica abaixo de 0,3 ponto. No Refinar, em quase empate, ganha a que troca menos peças, e o limite de preço conta só as peças novas.

## Decisões tomadas no caminho

- Fica numa pasta própria do projeto do AI Table Tennis, com as cores dele, e funciona dos dois jeitos: sozinho, no arquivo de dois cliques, ou dentro do site, em Raquete.
- Dentro do site ele roda numa "sombra" da página (shadow DOM): o estilo de um não mexe no do outro. A raquete fica na conta e só muda quando a pessoa manda guardar; o que se testa na bancada não conta.
- O programa pronto é um arquivo só, porque "sem servidor" tem de valer também para quem não programa.
- Dourado é sempre o forehand e branco é o backhand, na raquete, no radar e nas barras.
- A primeira visita abre com uma raquete de exemplo, para o 3D e as notas já aparecerem. "Começar do zero" limpa.
- As notas do catálogo são simuladas com todas as borrachas na mesma madeira, porque as notas dos fabricantes não se comparam.
- Se o navegador não deixar a busca rodar fora da tela, ela roda na própria tela, que para por alguns segundos.
- No arquivo de dois cliques, a escolha fica guardada só no navegador da pessoa, e nada é enviado. No site, nada fica no navegador, que pode ser de mais de uma pessoa.

## O que falta

- Ninguém comparou as notas com jogadores de verdade.
- A divisão da espessura entre as lâminas, no 3D, é típica e não medida.
- Só madeiras de cabo clássico (shakehand). Caneta não entrou.
- DHS, Joola e Victas ficaram de fora: não deu para ler as especificações nos sites delas. As Hurricane são as versões vendidas pela Nittaku.
- Preços envelhecem. Para atualizar, edite `src/dados` e rode `npm run pronto`.

Fonte das letras: Barlow Condensed, licença OFL (`src/fontes/OFL.txt`). Nomes e marcas são dos seus donos; não há ligação com nenhum fabricante.
