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

1. **Tamanho da mesa...**: informe a área da sua máquina.
2. **Placa de isopor...**: informe o tamanho da placa e onde ela está.
3. Clique em **Sanca...**, desenhe as peças ou abra um arquivo.
4. Ajuste as abas **Corte** e **Máquina**.
5. Clique em **Cortar**, leia os avisos e confira a simulação do fio.
6. Clique em **Salvar G-code** e carregue o `.tap` no Mach3.

Antes do primeiro corte real, rode o programa no Mach3 com o fio frio e sem material.

## Desenhar

A área branca é a **mesa da máquina em escala real**, com réguas em mm. Informe o tamanho
da sua em **Tamanho da mesa...**. A posição da peça na mesa é a posição do corte.

Em **Placa de isopor...** informe o tamanho da placa e a que distância do X0 Y0 ela está.
Ela aparece em azul, **nunca é cortada**, e o programa avisa se alguma peça passar dela. Se
você desenhar a placa como um retângulo em volta das peças, ele pergunta se é a placa antes
de gerar o corte.

O botão **Sanca...** traz perfis prontos (cavada, arredondada, ondulada, clássica, reta e com
aba para LED). Escolha o modelo, quanto avança no teto, quanto desce na parede e quantas
peças. O desenho é a sanca **vista de lado**; o comprimento dela é o da placa no sentido do
fio. Depois dá para mudar o formato com **Curvar lado** e **Vértices**.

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
| Cantos exatos (G61) | Cantos mais vivos, mas o fio para neles e derrete um pouco mais. |

O zero da peça (X0 Y0) deve ficar com o fio **fora do bloco**.

## Como o trajeto é feito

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
