# Alocação de mercadorias em gôndolas

Projeto de Programação Matemática sobre o **Bin Packing Problem (BPP)** aplicado à
organização de produtos de supermercado em gôndolas.

## Problema abordado

Cada família de produtos tem uma largura média. O objetivo é colocar todas as
famílias no menor número possível de gôndolas, respeitando:

- cada gôndola tem capacidade de `400 cm` (`4` prateleiras de `100 cm`);
- cada família ocupa `largura média x número de frentes`;
- alimentos e produtos de limpeza não podem compartilhar uma gôndola;
- cada item deve ser alocado em exatamente uma gôndola.

O modelo é um problema de programação inteira mista (MILP), resolvido no projeto
com CBC/PuLP e, no comparativo, com Gurobi e SCIP.

## Estrutura dos arquivos

| Arquivo | Função |
|---|---|
| `Product Information.csv` | Dados originais das famílias de produtos. |
| `data.py` | Lê o CSV, classifica as famílias em `Alimento`, `Limpeza` ou `Outros`, converte polegadas para centímetros e filtra os dados usados. |
| `solver.py` | Executa uma instância com PuLP e o solver CBC, imprimindo a alocação ótima. |
| `solvers_comparativo.py` | Gera instâncias, calcula limites com FFD e compara Gurobi com SCIP. |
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

Para cada item `i` e gôndola candidata `j`:

- `x[i,j] = 1` se o item `i` for colocado na gôndola `j`;
- `y[j] = 1` se a gôndola `j` for utilizada;
- `t[j] = 1` se a gôndola `j` for de alimentos; `0` se for de limpeza.

O objetivo é:

```text
minimizar  soma(y[j])
```

As principais restrições implementadas são:

```text
soma_j x[i,j] = 1                         cada item é alocado uma vez
soma_i largura[i] x[i,j] <= 400 y[j]      capacidade da gôndola
x[i,j] <= t[j]                             alimentos só em gôndolas de alimento
x[i,j] <= 1 - t[j]                         limpeza só em gôndolas de limpeza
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
- o número mínimo de gôndolas;
- o tempo de processamento;
- a composição e a ocupação de cada gôndola.

Se o PowerShell bloquear a ativação do ambiente virtual, é possível executar
diretamente pelo interpretador do ambiente:

```powershell
.\venv\Scripts\python.exe solver.py
```

## Comparação entre Gurobi e SCIP

O comparativo executa cinco instâncias:

```text
(20 itens, 3 frentes), (40, 3), (55, 3), (55, 5), (55, 8)
```

Execute-o na mesma pasta:

```powershell
python solvers_comparativo.py
```

Esse script:

1. seleciona subconjuntos estratificados dos dados;
2. multiplica a largura pelo número de frentes;
3. calcula um limite inferior pela soma das larguras;
4. calcula um limite superior usando **First-Fit Decreasing (FFD)**;
5. usa o limite superior como número de gôndolas candidatas;
6. resolve cada instância com Gurobi e SCIP, com limite de 60 segundos;
7. valida independentemente as alocações;
8. salva `resultados_solvers.csv` e as instâncias em `instancias/`.

### Requisitos adicionais do comparativo

`solvers_comparativo.py` importa `gurobipy` e `pyscipopt`, portanto:

- o Gurobi precisa estar instalado e ter uma licença válida;
- o SCIP/PySCIPOpt precisa estar disponível no ambiente Python;
- os dois pacotes são mais sensíveis à versão do Python e do sistema operacional
  do que PuLP.

Uma licença restrita do Gurobi pode limitar o tamanho do modelo. O código evita
executar Gurobi quando o número estimado de variáveis ou restrições ultrapassa
`2000`, mas continua executando SCIP.

### Comparação com instâncias sintéticas maiores

Para testar tamanhos acima das 55 famílias disponíveis nos dados reais sem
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

Por padrão são comparados tamanhos de 55, 75 e 100 itens, com 3 e 8 frentes,
três repetições por instância e limite de 60 segundos. Ambos os solvers usam
uma thread; a ordem de execução alterna entre repetições. Para incluir também 5
frentes ou testar uma amostra menor:

```powershell
.\venv\Scripts\python.exe experimentos_sinteticos.py --frentes 3 5 8
.\venv\Scripts\python.exe experimentos_sinteticos.py --tamanhos 56 --frentes 3 --repeticoes 1
```

Esse fluxo é separado do comparativo antigo: não sobrescreve
`Product Information.csv`, `solvers_comparativo.py` nem
`resultados_solvers.csv`. Ele usa o mesmo modelo e os validadores existentes,
sem aplicar o teto de 2.000 variáveis do comparativo antigo.
O comparativo antigo não fixava o número de threads do SCIP; por isso, os
tempos históricos nele registrados não devem ser tratados como uma comparação
controlada de uma thread sem uma nova execução.

## O que são FFD e BFD neste projeto?

O First-Fit Decreasing também está implementado na função `ffd` de
`solvers_comparativo.py`, para obter o limite superior (`UB (FFD)`) e
dimensionar o modelo. A execução independente das heurísticas FFD e BFD está
em `heuristica.py`, com validação da solução e medição de tempo.

## Como interpretar o CSV de resultados

As colunas mais importantes de `resultados_solvers.csv` são:

- `Status`: solução ótima, factível por timeout ou outro status;
- `Gôndolas`: valor da solução inteira encontrada;
- `Bound`: limite dual do solver;
- `Gap (%)`: diferença percentual entre a solução inteira e o bound;
- `Tempo (s)`: tempo gasto pelo solver;
- `Nós`: nós explorados na árvore de branch-and-bound;
- `LB`: limite inferior calculado pela soma das larguras;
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
- Não há suíte de testes automatizados no repositório; a validação das soluções
  do comparativo é feita pela função `validar_solucao`.

## Relação com o enunciado

O projeto atende à parte de modelagem e à resolução por um solver livre (SCIP) e
um solver comercial (Gurobi), além de possuir uma heurística FFD. Para cumprir
integralmente a exigência de um método alternativo apresentado separadamente,
seria recomendável incluir no relatório uma execução própria do FFD, com tempo,
número de gôndolas e comparação com `LB` e com a solução dos solvers.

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
.\venv\Scripts\python.exe heuristica.py --metodo ffd --frentes 3
.\venv\Scripts\python.exe heuristica.py --metodo bfd --frentes 3
```

O FFD ordena cada categoria pela maior largura e escolhe a primeira gôndola
possível. O BFD também ordena decrescentemente, mas escolhe a gôndola cujo
espaço residual ficará menor. Em ambos os casos a separação entre categorias é
preservada. A função `validar` verifica cobertura, capacidade e compatibilidade
antes de imprimir os resultados.

## Relatório em LaTeX

O relatório está em `../relatorio/`. A organização segue exatamente os cinco
itens do enunciado: introdução, modelagem matemática, solução via solvers,
método alternativo e conclusão. Antes da entrega:

- substitua os campos entre colchetes da capa;
- execute o comparativo e transcreva os resultados para `section/solucao.tex`;
- inclua as referências adicionais realmente utilizadas;
- compile `main.tex` duas vezes (e execute BibTeX, se necessário) para atualizar
  referências e sumário.
