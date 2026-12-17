<img src="src/jetracing/assets/logo.png" alt="JEtracing" width="160">

# JEtracing

Sistema de corte da **JE Molduras**.

Transforma desenhos (DXF, SVG, DC1, JSON) em G-code do **Mach3** para cortar EPS e XPS
com fio quente. Funciona offline, no desktop (Windows e macOS) ou no navegador.

## Instalar e abrir

Siga a parte do seu sistema. Precisa de internet só para instalar; depois o programa
funciona sem ela.

### Mac

**1. Instale o Python 3.11** (uma vez só). Abra a
[página do Python 3.11.9](https://www.python.org/downloads/release/python-3119/), baixe o
**macOS 64-bit universal2 installer**, abra o arquivo e avance até o fim. Serve para Mac
Intel e Apple Silicon (M1, M2...).

**2. Baixe e instale o JEtracing** (uma vez só). Abra o **Terminal** (Cmd + Espaço, digite
`Terminal`) e cole:

```bash
cd ~
git clone https://github.com/eduardobbr/JEtracing.git
cd JEtracing
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Se o Mac pedir para instalar as "ferramentas de linha de comando", aceite, espere terminar
e cole de novo.

**3. Abra o programa.** É este o comando do dia a dia:

```bash
cd ~/JEtracing && .venv/bin/python jetracing-gui
```

### Windows 10 e 11

**1. Instale o Python 3.11** (uma vez só). Abra a
[página do Python 3.11.9](https://www.python.org/downloads/release/python-3119/), baixe o
**Windows installer (64-bit)** e clique em **Install Now**.

**2. Instale o Git** (uma vez só) por [git-scm.com](https://git-scm.com/download/win), com as
opções que já vêm marcadas.

**3. Baixe e instale o JEtracing** (uma vez só). Abra o **Prompt de Comando** (tecla Windows,
digite `cmd`) e cole:

```bat
cd /d %USERPROFILE%
git clone https://github.com/eduardobbr/JEtracing.git
cd JEtracing
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**4. Abra o programa.** É este o comando do dia a dia:

```bat
cd /d %USERPROFILE%\JEtracing && .venv\Scripts\python jetracing-gui
```

### Atualizar

Feche o programa e rode:

| Mac | Windows |
|---|---|
| `cd ~/JEtracing` | `cd /d %USERPROFILE%\JEtracing` |
| `git pull` | `git pull` |
| `.venv/bin/python -m pip install -r requirements.txt` | `.venv\Scripts\python -m pip install -r requirements.txt` |

### Se não abrir

| Mensagem | O que fazer |
|---|---|
| `command not found: python3.11` ou `py não é reconhecido` | O Python 3.11 não foi instalado. Faça o passo 1, feche o terminal e abra de novo. |
| `git não é reconhecido` | Instale o Git, feche o Prompt e abra de novo. |
| `destination path 'JEtracing' already exists` | O projeto já foi baixado. Pule a linha do `git clone`. |
| `No such file or directory: .venv/bin/python` | Falta a instalação. Refaça o passo em que se baixa e instala o JEtracing. |
| `No module named 'tkinter'` | Este Python veio sem janelas. Use o instalador do passo 1, apague a pasta `.venv` e instale de novo. |
| `No module named 'ezdxf'` | Rode de novo a linha do `pip install`. |

## Primeiro corte

1. **Mesa...**: informe a área da sua máquina.
2. **Placa de isopor...**: informe o tamanho da placa e onde ela está. O programa abre sempre sem placa.
3. Clique em **Modelos...**, desenhe as peças ou abra um arquivo.
   Para repetir até encher a placa, clique em **Preencher placa...**.
4. Ajuste as abas **Corte**, **Soltar** e **Máquina**.
5. Clique em **Cortar**, leia os avisos e confira a simulação do fio.
6. Clique em **Salvar G-code** e carregue o `.tap` no Mach3.

Antes do primeiro corte real, rode o programa no Mach3 com o fio frio e sem material.

## Desenhar

A área branca é a **mesa da máquina em escala real**, com réguas em mm. Informe o tamanho
da sua em **Mesa...**. A posição da peça na mesa é a posição do corte.

Em **Placa de isopor...** informe o tamanho da placa e a que distância do X0 Y0 ela está.
Ela aparece em azul, **nunca é cortada**, e o programa avisa se alguma peça passar dela. Se
você desenhar a placa como um retângulo em volta das peças, ele pergunta se é a placa antes
de gerar o corte.

O botão **Modelos...** traz 72 peças prontas, separadas em abas: sancas, cornijas, janelas e
portas, peitoris, frisos e rodapés, colunas e fachada (arcos, frontões, balaústre, capitel,
painéis). Escolha o modelo, as medidas e quantas peças. As molduras aparecem **vistas de
lado**; o comprimento delas é o da placa no sentido do fio. Depois dá para mudar o formato com
**Curvar lado** e **Vértices**.

O botão **Preencher placa...** repete o que você desenhou até não caber mais:

- Com peças selecionadas, repete só elas. Sem seleção, repete o desenho todo, alternando as
  peças diferentes.
- O programa testa várias arrumações (fileiras, pares encaixados, padrões repetidos), gira
  as peças de 90 em 90 graus se você deixar, e fica com a que couber mais. Não há garantia
  matemática de ser o máximo absoluto.
- Menos espaço entre as peças cabe mais, até o mínimo em que o fio passa na ida e na volta.
  Com 6 mm a entrada e saída nas quinas cabe inteira.
- O que não foi selecionado fica no lugar. Clicar de novo refaz as cópias; **Desfazer** volta.
- O limite é de 300 peças por placa.

As medidas aparecem enquanto você desenha, move ou redimensiona. Em vermelho, o tamanho
da peça; em verde, a distância até as peças vizinhas; em marrom, até a borda da mesa.
Marque **Todas as medidas** para ver o tamanho de todas as peças.

| Ferramenta | Tecla | Uso |
|---|---|---|
| Selecionar | V | Clique ou arraste uma caixa (Shift soma). Arraste para mover, use as alças para tamanho e giro |
| Vértices | N | Arraste pontos; duplo clique na linha cria um; Delete apaga |
| Cortar placa | K | Divide a placa: clique dois pontos, ou digite `100` (mm da esquerda) ou `h50` (mm de baixo) |
| Lápis | B | Segure o botão e desenhe à mão livre; o traço é suavizado e fecha sozinho |
| Linha | L | Clique os pontos; feche no primeiro ou termine com Enter |
| Retângulo, Círculo, Arco, Polígono | R, C, A, P | Clique os pontos ou arraste |
| Curva livre | U | Clique os pontos por onde a curva passa; feche no primeiro ou termine com Enter |
| Curvar lado | D | Puxe um lado reto, ou clique nele e digite a altura da curva |
| Texto | T | Qualquer fonte TrueType instalada |
| Aparar | X | Remove o trecho entre dois cruzamentos |
| Arredondar | F | Arredonda cantos com o raio escolhido |
| Medir | M | Distância, diferença em X e Y e ângulo |
| Mover vista | H | O botão direito arrastado faz o mesmo |

Para medidas exatas, digite durante o desenho e tecle Enter:

| Digite | Resultado |
|---|---|
| `100;50` | Posição x;y. No segundo ponto do retângulo, largura e altura |
| `50` ou `d100` | Raio ou diâmetro do círculo |
| `120` ou `120<45` | Comprimento da linha, ou comprimento e ângulo |
| `@80;0` | Deslocamento a partir do último ponto |

Na aba **Peça** dá para digitar posição, largura, altura e giro, alinhar, repetir em
grade, criar contornos paralelos e escolher onde o corte entra e sai. Furos acompanham a
peça ao mover e girar, mas não mudam de tamanho com ela.

Se o arquivo tem muitas peças e não cabe na mesa, selecione as que vai cortar e use o botão
direito > **Cortar só a seleção**.

A versão web não tem as ferramentas de desenho.

## Configurar a máquina

| Campo | Como preencher |
|---|---|
| A máquina recua o fio pelo eixo Z | Deixe desmarcado se o fio não sai do material. |
| Aquecimento antes do corte | Tempo entre ligar o fio (`M3`) e começar a andar. |
| Mach3 com G4 em milissegundos | Marque se, em *Config > General Config*, essa opção estiver ativa. Errar aqui faz o corte começar com o fio frio. |
| Potência do fio (S) | Use 0 se a temperatura é ajustada na fonte. |
| Largura do corte (kerf) | Corte um quadrado de 100 mm com kerf 0. O valor é 100 menos a medida obtida. |
| Distância mínima até onde o fio já passou | Comece com 0,3 mm. Aumente se a espuma derreter entre duas passadas. |
| Velocidade de deslocamento | Só vale **fora** da placa. Dentro do isopor o fio precisa derreter o caminho e anda, no máximo, na velocidade de corte. Sem placa informada, tudo vai na velocidade de corte. |
| Cantos exatos (G61) | Cantos mais vivos, mas o fio para neles e derrete um pouco mais. |

### Aba Soltar: para a peça não colar no bloco

Tudo aqui é feito só com caminho, velocidade e pausa; a temperatura continua na sua fonte.

| Campo | De fábrica | O que faz |
|---|---|---|
| Avanço nas quinas e no fim | 1,5 mm | O fio passa da quina, dá a volta na sobra e entra no outro lado. No fim do corte, segue em frente antes de sair. |
| Pausa depois do avanço | 0,3 s | Espera o meio do fio chegar. Fica na sobra, não na peça. |
| Pausa nas quinas de dentro | 0 | Ali o fio não pode passar reto. Se sair arredondada, teste 0,3 s. |
| Distância entre a entrada e a saída | 1,5 mm | O fio sai por uma linha diferente da que entrou. Em vão apertado, usa o que couber. |
| Velocidade na saída | 1,4 x | Saída da peça e volta ao X0 Y0. Se o fio arquear ou puxar a espuma, use 1. |
| Micro-pontes por peça | 0 | Desvios rápidos pela sobra nos lados retos mais longos. |
| Comprimento, altura e velocidade do salto | 3 mm, 2 mm, 2 x | Formato do desvio. |

**As pausas são em segundos.** O programa escreve `G4 P0.3` ou `G4 P300` conforme a opção
"Mach3 com G4 em milissegundos" da aba Máquina. Com ela errada, `P300` seria 5 minutos parado.

**A micro-ponte não prende a peça** como numa fresa: o fio corta também durante o salto. O
que fica é um ressalto na peça, para destacar ou lixar.

O zero da peça (X0 Y0) deve ficar com o fio **fora do bloco**.

## Como o trajeto é feito

- **O caminho é o mais rápido entre os calculados.** O programa planeja de várias formas e
  fica com a de menor tempo. Em geral ganha o corte em corrente: ao chegar à quina de uma
  peça, o fio passa para a vizinha, corta, volta e continua de onde parou. Peças empilhadas
  têm as laterais cortadas numa subida só. Para economizar, deixe as peças alinhadas, perto
  umas das outras (uns 6 mm) e perto do X0 Y0.
- **Nas quinas o fio passa reto e volta pela sobra,** porque o meio dele anda atrasado e
  arredondaria o canto. Se a vizinha estiver perto demais, a volta diminui ou não é feita.
- **O fio não repassa.** Ele fica sempre a pelo menos a **distância mínima** (aba Corte,
  0,3 mm de fábrica) das outras peças e de onde já passou. A única exceção é o ponto em que
  o contorno começa e termina: sem fechar ali, a peça não se solta. A entrada e a saída
  usam linhas diferentes.
- **O fio não atravessa peças.** Sem recuo, furos não são cortados, e o programa avisa.
- Se não existir caminho que respeite as duas regras, o G-code **não é gerado** e a
  mensagem diz o que afastar.
- **Para dividir a placa,** o fio entra por uma borda, sai pela outra e dá a volta **por
  fora** até o próximo corte. A linha precisa ir de borda a borda, e não se mistura com
  peças fechadas no mesmo programa.
- **Com recuo em Z:** cada contorno é cortado separadamente, de dentro para fora.
- Contornos externos são peças, os de dentro são furos, e assim por diante. Se o
  desenho tem a moldura da placa, responda **Sim** quando o programa perguntar, ou use o
  botão direito > **É a placa de isopor**; senão as peças são tratadas como furos.
- Curvas saem como segmentos `G1` com erro máximo de 0,02 mm, sem depender do
  "IJ Mode" do Mach3.

## Formatos

| Formato | Suporte |
|---|---|
| DXF | Linhas, arcos, círculos, elipses, splines, polilinhas (inclusive R12), blocos e textos simples |
| SVG | Formas, caminhos, transformações e `use`. Textos devem ser convertidos em curvas |
| DC1 | Desenhos `.dc1`: linhas e polilinhas com arcos (analisado com a versão 1.06); o que não for reconhecido é avisado |
| JSON | Formato do JEtracing, com entrada e sentido |
| G-code | `.tap`, `.nc`, `.gcode`, `.ngc`, `.cnc`, `.txt`: recupera os trajetos em XY |

Objetos não suportados são sempre informados. DWG, CDR, AI e PDF precisam ser
exportados como DXF ou SVG.

## Outros comandos

No Windows, troque `.venv/bin/python` por `.venv\Scripts\python`.

```bash
.venv/bin/python jetracing-gui desenho.dxf   # abre já com um desenho
.venv/bin/python jetracing-web               # versão web: http://localhost:5001
.venv/bin/python -m pytest                   # testes
```

A web só aceita acessos do próprio computador. Para liberar na rede:
`JETRACING_HOST=0.0.0.0`. Veja [docs/WEB_DEPLOYMENT.md](docs/WEB_DEPLOYMENT.md).

## Executável para Windows

No GitHub, em *Actions > Build JEtracing for Windows*, escolha o perfil. O processo roda
os testes, empacota (x86 e x64) e executa o `JEtracing.exe --self-test` antes de publicar.
Distribua a pasta inteira, não só o `.exe`.

## Problemas

Configurações e log ficam em `%APPDATA%\JEtracing` (Windows) ou `~/.jetracing` (macOS).
Envie o `jetracing.log` ao relatar um erro.

## Biblioteca

```python
from jetracing.core.postprocessor import generate_gcode
from jetracing.core.settings import JobSettings
from jetracing.core.toolpath import plan_job
from jetracing.importers import load_drawing

settings = JobSettings(feed_rate=400, kerf=1.2)
plan = plan_job(load_drawing("peca.dxf").contours, settings)
print(generate_gcode(plan, settings))
```

`jetracing.GCodeGenerator`, a API antiga de baixo nível, continua disponível.

## Licença

Livre para uso pessoal e comercial.
