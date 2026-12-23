// Os dados do catálogo. Todo valor diz de onde veio: `fonte` (a página do fabricante, em fontes.json) ou `estimado` (o porquê do palpite).
export type Origem = {fonte?: string; estimado?: string; nota?: string; texto?: string};
export type Valor<T = number> = Origem & {valor: T; escala?: string; moeda?: string};

export type Tipo = "lisa" | "pinos-curtos" | "pinos-medios" | "pinos-longos" | "anti";
export type Familia = "tensor" | "hibrida" | "pegajosa" | "classica";
export type Espessura = {rotulo: string; mm: number};

export type Borracha = {
  id: string; marca: string; nome: string; tipo: Tipo; familia: Familia; popular: boolean; apelidos: string[];
  velocidade: Valor; efeito: Valor; controle: Valor | null; arco: Valor | null; dureza: Valor | null;
  espessuras: Valor<Espessura[]>; preco: Valor;
};

export type Madeira = {
  id: string; marca: string; nome: string; classe: string; popular: boolean; apelidos: string[]; forma: string; generica?: boolean; descricao?: string;
  camadas: number; fibra: string | null; posicaoDaFibra: "interna" | "externa" | null; externa: "macia" | "média" | "dura" | null;
  espessura: Valor; peso: Valor; face: Valor<number[]>; reacao: Valor; vibracao: Valor; preco: Valor;
};

export type Lado = "fh" | "bh";
/** Uma borracha com a esponja escolhida: `esponja` é a posição na lista de espessuras dela. */
export type Escolha = {borracha: string; esponja: number};
export type Montagem = {madeira: string | null; fh: Escolha | null; bh: Escolha | null};
