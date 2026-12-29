# Relatório da revisão de 29/12/2026

Branch `integridade-e-desempenho`, a partir de `f2ea155`. Só no computador: nada foi enviado ao GitHub nem instalado no site em uso.

Tipos de dado citados: **simulado** (inventado para o teste), **gravado** (manchas da bola de um vídeo real, sem imagem) e **real** (vídeo de verdade, por inteiro).

## O que foi corrigido

| Problema | Antes | Agora |
|---|---|---|
| Corrigir o placar | O set e o lado só mudavam na conferência seguinte: o 19º ponto ficava no set 2 | Mudam ao salvar, em todos os vídeos da partida. O começo de set marcado à mão continua |
| Sets do vídeo | Só mudavam depois de uma análise, e o vídeo era montado com a conta velha | Mudam na hora, sem análise. Set que a partida não tem gera aviso e nada se perde |
| Vídeo montado com placar velho | Sem aviso | Aviso e botão para refazer, sem seguir a bola de novo |
| Marca de onde a bola caiu | Trocar o vencedor passava a marca para a outra pessoa | Sai da conta e a tela pede o lugar. Desfazer a troca a devolve |
| Continuar um envio | Bastavam nome e tamanho: dois arquivos viravam `AAAABBBB` | O começo do arquivo precisa ser igual. Se não for, começa outro envio e o parado fica |
| Duas abas no mesmo envio | Um pedaço recusado podia gravar por cima do aceito | Só grava depois de confirmada a vez |
| Vídeo sem pontos | Não dava para marcar à mão | Dá, também com todos os pontos descartados. O trecho precisa caber no vídeo |
| Quem sacou | Não dava para corrigir | Eu, Adversário, Não sei ou Usar detecção. Guardado à parte, vale em filtros, contas, planilha e vídeo |
| Mapa e treino | Zona com mais perdas era tratada como ponto fraco; o erro de saque entrava na conta das 9 zonas | Mostra onde se perde mais e, à parte, quanto cada bola custa em cada zona. Sem ver onde caiu, não aponta lugar |

## Precisão (gravado: partida de TV, reservada para medir)

A separação dos pontos não foi alterada, e a conta histórica deu o mesmo antes e depois, rali por rali: 40 de 44 ralis; quem sacou, 25 de 33;
quem perdeu, 25 de 31; com certeza alta, 10 de 10.

Avaliação nova, um a um (regra em `exemplos/AVALIAR.md`):

| Medida | Valor |
|---|---|
| Precisão | 82,0% (41 de 50 trechos) |
| Revocação | 93,2% (41 de 44 ralis) |
| F1 | 87,2% |
| Ralis partidos / trechos que juntam ralis | 0 / 0 |
| Quem sacou | 25 de 33 palpites, em 41 pares |
| Quem perdeu | 26 de 32: certeza alta 10 de 10, média 13 de 18, abaixo do mínimo 3 de 4 |

Os 41 pares não contradizem os 40 ralis históricos: a regra antiga juntava dois trechos num rali só. Nove trechos continuam sem rali e ninguém os
reviu no vídeo, então não dá para chamá-los de erro. Os tempos saem com `python teste_partida.py --lista`.

## Desempenho

Intel i5-9400F, AMD RX 6600, 32 GB, Windows 11.

**Um toque na conferência** (simulado, sem compressão, mediana de 12):

| Pontos | O que mudou | Bytes | Consultas | Linhas regravadas | Tempo |
|---|---|---|---|---|---|
| 20 | como terminou | 18.387 → 748 | 9 → 6 | 21 → 1 | 17,4 → 3,5 ms |
| 100 | como terminou | 91.896 → 748 | 9 → 6 | 101 → 1 | 59,6 → 3,5 ms |
| 200 | como terminou | 185.124 → 805 | 9 → 6 | 201 → 1 | 112,5 → 3,6 ms |
| 200 | quem ganhou | 185.133 → 193.717 | 9 → 10 | 201 → 1 | 118,2 → 60,0 ms |

Trocar quem ganhou ainda devolve a lista inteira, com 5% mais bytes, porque o placar de todos muda. Agora ela viaja comprimida.

**Guardar a bola enquanto ela é seguida** (simulado):

| Quadros | Gravado em disco | Tempo somado | Retomar |
|---|---|---|---|
| 9.000 | 9,0 → 0,6 MB | 0,6 → 0,4 s | 12 → 19 ms |
| 54.000 (30 min) | 325,6 → 3,6 MB | 19,8 → 0,8 s | 88 → 160 ms |

O resultado final é igual ao de uma vez só, e vídeos começados na versão antiga continuam.

**Uma análise inteira** (real, 1 minuto de jogo, com a bola seguida na placa de vídeo):

| Etapa | Total | Processador |
|---|---|---|
| Preparar o vídeo | 62,8 s | 238,4 s |
| Analisar o jogo | 23,9 s | 89,4 s |
| Seguir a bola | 56,5 s | não medido |
| Separar os pontos | 3,5 → 3,5 s | 3,4 → 3,4 s |
| Montar o vídeo | 40,6 → 40,5 s | 158,4 → 157,6 s |

**A análise do vídeo não ficou mais rápida nesta revisão.** Código antigo e novo deram os mesmos 5 pontos, os mesmos números e um vídeo montado
idêntico nos 1.266 quadros. Nenhum quadro é pulado e o rastreamento não foi tocado. As etapas de preparar e analisar rodaram só no código novo.

## Testes

Passaram na cópia limpa: site (270), `teste_avaliar`, `teste_placar`, `teste_mesa`, `teste_pontos`, `teste_olhar`, `teste_velocidade`, `teste_som`,
`teste_video`, `teste_placa` (com a RX 6600), `teste_partida`, `teste_servidor`, `teste_sistema`, `teste_telas` (computador, celular e celular
pequeno) e os dois do montador. `makemigrations --check` não acha nada a mudar. Os 30 primeiros testes de integridade, rodados no código antigo, deram 24 falhas (contando os casos dentro de um mesmo teste) e 1 erro.

Numa cópia do banco em uso, os 150 pontos ficaram iguais depois da migração e 49 páginas abriram.

## Migração

`0006_correcoes_da_pessoa`: dois campos novos e, nas marcas já feitas, quem tinha perdido o ponto. Contas existentes continuam. Uma marca que já
tinha trocado de dono antes desta versão não dá para reconhecer: vale o vencedor atual.

## Limitações e pendências

- Linux não foi testado: as provas de lá rodam no GitHub, e nada foi enviado.
- Os celulares foram simulados no navegador. Nenhum aparelho de verdade foi usado.
- Falta medir partidas de celular, de lado e de fundo: não há amostra com gabarito e autorização. `exemplos/AVALIAR.md` diz como cadastrar.
- A precisão do sacador e de quem perdeu não melhorou sozinha. Melhorou o que a pessoa pode corrigir e o que as telas deixam de afirmar.
- "Onde cada bola custa mais" compara bolas do mesmo rali como se fossem independentes: é indício, não prova.
- Uma página de envio aberta na versão antiga precisa ser recarregada depois da atualização.

## Arquivos

- **Site:** `jogo/` `models`, `contagem`, `formularios`, `trabalho`, `videos`, `telas`, `telas_pontos`, `analise`, `recortes`, `mapa`, `treino`, `saque`, `momentos`, `relatorio`, `levar`, migração `0006`
- **Telas:** `conferir_pontos`, `video`, `partida`, `mapa`, `treino`, `faltou_ponto` (novo); `pontos.js`, `envio.js`, `mapa.js`, `resumo.js` (novo)
- **Vídeo montado:** `video.py`
- **Medição:** `avaliar.py`, `teste_avaliar.py`, `exemplos/AVALIAR.md` (novos), `teste_partida.py`
- **Testes:** `test_integridade`, `test_quem_sacou` (novos), `test_mapa`, `test_videos`, `teste_sistema.py`, `teste_telas.mjs`
- **Outros:** `LEIAME.md` e as provas do GitHub

## Como validar

1. Edite o placar de uma partida com vídeo e veja os sets mudarem em "Ponto a ponto".
2. Na conferência, marque onde a bola caiu, troque quem ganhou e destroque.
3. Pare um envio no meio, escolha outro vídeo e depois o primeiro.
