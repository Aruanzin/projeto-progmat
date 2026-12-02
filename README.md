# Alocação de mercadorias em gôndolas

Projeto de Programação Matemática sobre o **Bin Packing Problem (BPP)** aplicado à
organização de produtos de supermercado em gôndolas.

## Problema abordado

Cada família de produtos tem uma largura média. O objetivo é colocar todas as
famílias no menor número possível de gôndolas, respeitando:

- cada gôndola tem `4` prateleiras, cada uma com capacidade de `120 cm`;
- cada família ocupa `largura média x número de frentes`;
- alimentos e produtos de limpeza não podem compartilhar uma gôndola;
- higiene pessoal pode compartilhar gôndola com alimentos ou produtos de limpeza;
- cada item deve ser alocado em exatamente uma gôndola.

O modelo é um problema de programação inteira mista (MILP), resolvido no projeto
com CBC/PuLP e, no comparativo, com Gurobi e SCIP.

## Estrutura dos arquivos

| Arquivo | Função |
|---|---|
| `Product Information.csv` | Dados originais das famílias de produtos. |
| `data.py` | Lê o CSV, classifica as famílias em `Alimento`, `Limpeza`, `Higiene Pessoal` ou `Outros`, converte polegadas para centímetros e filtra os dados usados. |
| `heuristica.py` | Implementa FFD por ordem decrescente de largura, respeitando capacidade por prateleira e compatibilidade entre categorias. |
| `solver.py` | Executa uma instância com PuLP e CBC, imprimindo a alocação e informando se ela é ótima ou apenas factível. |
| `solvers_comparativo.py` | Gera instâncias, registra o FFD e compara seus resultados com Gurobi e SCIP. |
| `instancias/` | Instâncias CSV geradas pelo comparativo. |
| `requirements.txt` | Dependências Python do projeto. |

> Os scripts usam caminhos relativos. Por isso, execute os comandos a partir da
> pasta `projeto-progmat`.

## Como o código funciona

### 1. Preparação dos dados

`data.py` procura palavras-chave no nome de cada família. Por exemplo, nomes que
contêm `soap`, `detergent` ou `cleaning` são classificados como `Limpeza`, e
nomes que contêm `fruit`, `cereal`, `meat` ou `pasta` são classificados como
`Alimento`. Famílias que não entram nessas listas ficam como `Outros` e são
descartadas do modelo.

A coluna `Avg width  (in)` é convertida para centímetros usando:

```text
largura_cm = largura_em_polegadas x 2,54
```

### 2. Modelo matemático

Para cada item `i`, gôndola candidata `j` e prateleira `p`:

- `x[i,j,p] = 1` se o item `i` for colocado na prateleira `p` da gôndola `j`;
- `y[j] = 1` se a gôndola `j` for utilizada;
- `t[j] = 1` se a gôndola `j` aceitar alimentos; `0` se aceitar limpeza.
  Higiene pessoal pode ser alocada nos dois tipos.

O objetivo é:

```text
minimizar  soma(y[j])
```

As principais restrições implementadas são:

```text
soma_j,p x[i,j,p] = 1                         cada item é alocado uma vez
soma_i largura[i] x[i,j,p] <= 120 y[j]        capacidade de cada prateleira
soma_p x[i,j,p] <= t[j]                       alimentos só com alimentos
soma_p x[i,j,p] <= 1 - t[j]                   limpeza só com limpeza
y[j] >= y[j+1]                             quebra de simetria
```

A última restrição faz com que as gôndolas sejam ativadas em ordem, reduzindo
soluções equivalentes que só diferem pelo número da gôndola.

## Execução rápida com CBC

Esta é a forma mais simples de entender e executar o modelo:

```powershell
cd "C:\Users\Usuario\WorkSpace\Prog Mat Proj\projeto-progmat"
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python solver.py
```

O script mostra:

- o número de itens filtrados;
- a capacidade e os limites de gôndolas;
- o status da solução;
- o número de gôndolas na solução encontrada e se a otimalidade foi provada;
- o tempo de processamento;
- a composição e a ocupação de cada gôndola.

Se o PowerShell bloquear a ativação do ambiente virtual, é possível executar
diretamente pelo interpretador do ambiente:

```powershell
.\venv\Scripts\python.exe solver.py
```

## Comparação entre Gurobi e SCIP

O comparativo executa três instâncias:

```text
(20 itens, 3 frentes), (40, 3), (65, 3)
```

Execute-o na mesma pasta:

```powershell
python solvers_comparativo.py
```

Esse script:

1. seleciona subconjuntos estratificados dos dados;
2. multiplica a largura pelo número de frentes;
3. calcula um limite inferior por volume e pelas categorias incompatíveis;
4. calcula um limite superior usando **First-Fit Decreasing (FFD)**;
5. usa o limite superior como número de gôndolas candidatas;
6. registra a alocação FFD e resolve cada instância com Gurobi e SCIP, com
   limite de 60 segundos;
7. valida independentemente todas as alocações factíveis;
8. salva `resultados_solvers.csv` e as instâncias em `instancias/`.

### Requisitos adicionais do comparativo

`solvers_comparativo.py` importa `gurobipy` e `pyscipopt`, portanto:

- o Gurobi precisa estar instalado e ter uma licença válida;
- o SCIP/PySCIPOpt precisa estar disponível no ambiente Python;
- os dois pacotes são mais sensíveis à versão do Python e do sistema operacional
  do que PuLP.

O comparativo tenta executar Gurobi para cada instância. A execução depende de
uma licença que cubra o tamanho do modelo; se o ambiente não disponibilizar
uma licença válida, o script registra Gurobi como indisponível e continua com
SCIP.

### Comparação com instâncias sintéticas maiores

Para testar tamanhos acima das 65 famílias disponíveis nos dados reais sem
alterar a base ou os resultados antigos, use `experimentos_sinteticos.py`:

```powershell
.\venv\Scripts\python.exe experimentos_sinteticos.py
```

O script cria uma pasta exclusiva por execução em `experimentos_sinteticos/`.
Ela contém arquivos CSV das bases sintéticas com a categoria, a largura
reamostrada e a família de origem, além dos resultados brutos e de um resumo.
As larguras são reamostradas com reposição dentro de cada categoria; por isso,
as instâncias são sintéticas e não devem ser apresentadas como observações
reais. A semente padrão é fixa para permitir reproduzir os dados.

Por padrão são comparados tamanhos de 65, 75 e 100 itens, com 3 frentes,
três repetições por instância e limite de 60 segundos. Ambos os solvers usam
uma thread; a ordem de execução alterna entre repetições. Para testar outros
números de frentes, cada família ainda precisa caber individualmente em uma
prateleira de 120 cm:

```powershell
.\venv\Scripts\python.exe experimentos_sinteticos.py --frentes 2 3
.\venv\Scripts\python.exe experimentos_sinteticos.py --tamanhos 56 --frentes 3 --repeticoes 1
```

Esse fluxo é separado do comparativo antigo: não sobrescreve
`Product Information.csv`, `solvers_comparativo.py` nem
`resultados_solvers.csv`. Ele usa o mesmo modelo e os validadores existentes,
e grava cada execução em uma pasta própria para não sobrescrever os resultados
anteriores.

## Como funciona o FFD neste projeto?

O FFD ordena as famílias pela largura decrescente e percorre as gôndolas e
prateleiras na ordem em que foram abertas. A família entra na primeira
prateleira com espaço e categoria compatível; caso não exista uma, abre-se uma
gôndola nova. Higiene pessoal é compatível com qualquer uma das categorias,
mas uma mesma gôndola nunca recebe simultaneamente alimentos e produtos de
limpeza. `heuristica.py` valida cada alocação antes de mostrá-la.

## Como interpretar o CSV de resultados

As colunas mais importantes de `resultados_solvers.csv` são:

- `Status`: solução ótima, factível por timeout ou outro status;
- `Gôndolas`: valor da solução inteira encontrada;
- `Bound`: limite dual do solver;
- `Gap (%)`: diferença percentual entre a solução inteira e o bound;
- `Tempo (s)`: tempo gasto pelo solver;
- `Nós`: nós explorados na árvore de branch-and-bound;
- `LB`: limite inferior baseado no volume total e na incompatibilidade entre
  alimentos e produtos de limpeza;
- `UB (FFD)`: quantidade de gôndolas obtida pelo FFD;
- `Solução válida`: validação independente da alocação.

Se o status for `Factível (timeout)`, a solução encontrada é válida, mas o solver
não conseguiu provar a otimalidade dentro dos 60 segundos.

## Cuidados e limitações

- A classificação depende exclusivamente de palavras-chave em inglês; uma nova
  família pode ser classificada incorretamente ou cair em `Outros`.
- O modelo usa largura média, não a distribuição de larguras individuais.
- A capacidade é uma dimensão linear; não há posicionamento 2D/3D nem altura,
  peso ou compatibilidade detalhada entre produtos.
- `solver.py` usa `NUM_FRENTES = 3` e trabalha diretamente com o CSV original.
- `solvers_comparativo.py` gera/reescreve as instâncias e o arquivo
  `resultados_solvers.csv`.
- Cada família precisa caber individualmente em uma prateleira de 120 cm;
  instâncias com mais frentes que violem esse limite são inviáveis para este
  modelo.
- Os testes automatizados da heurística verificam capacidade por prateleira e
  compatibilidade das categorias.

## Relação com o enunciado

O projeto inclui um modelo exato com CBC, além das implementações comparativas
com SCIP e Gurobi, e apresenta o FFD como método heurístico independente. O
relatório compara a solução factível com um limite inferior, sem confundir
esse limite com o ótimo certificado.

## Gurobi com licença acadêmica USP

Não é necessário colocar usuário, senha ou chave no código. A licença deve ser
instalada no computador de cada integrante, de forma local e privada:

1. Acesse o [portal acadêmico do Gurobi](https://www.gurobi.com/academia/),
   crie uma conta usando o e-mail institucional USP e confirme o vínculo
   acadêmico.
2. No portal, abra **Academic License** e siga as instruções para instalar a
   licença no Windows. O comando de ativação normalmente é fornecido pelo
   próprio portal e varia conforme a versão.
3. Instale o pacote no ambiente do projeto:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

4. Verifique a licença sem imprimir seu conteúdo:

```powershell
.\venv\Scripts\python.exe -c "import gurobipy as gp; e=gp.Env(empty=True); e.setParam('OutputFlag', 0); e.start(); print('Gurobi licenciado:', gp.gurobi.version()); e.dispose()"
```

O ambiente deste projeto já possui `gurobipy` e uma licença local detectável.
O arquivo de licença não deve ser enviado ao repositório, compactado no
trabalho ou compartilhado. Se a licença não for encontrada, o comparativo
continua executando SCIP e registra `Gurobi indisponível`.

## Execução dos métodos

Os caminhos dos dados são resolvidos a partir da localização dos scripts, então
os comandos funcionam mesmo quando chamados de outra pasta:

```powershell
.\venv\Scripts\python.exe solver.py
.\venv\Scripts\python.exe solvers_comparativo.py
.\venv\Scripts\python.exe heuristica.py --frentes 3
```

O FFD ordena as famílias pela maior largura e escolhe a primeira prateleira
possível dentro de uma gôndola compatível. A validação verifica que cada
família aparece uma vez, que nenhuma prateleira excede 120 cm e que alimentos
e produtos de limpeza não compartilham gôndola.

## Relatório em LaTeX

O relatório está em `../relatorio/`. A organização segue exatamente os cinco
itens do enunciado: introdução, modelagem matemática, solução via solvers,
método alternativo e conclusão. Antes da entrega:

- substitua os campos entre colchetes da capa;
- execute o comparativo e transcreva os resultados para `section/solucao.tex`;
- inclua as referências adicionais realmente utilizadas;
- compile `main.tex` duas vezes (e execute BibTeX, se necessário) para atualizar
  referências e sumário.
