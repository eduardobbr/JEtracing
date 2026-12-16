<img src="src/jetracing/assets/logo.png" alt="JEtracing" width="160">

# JEtracing

Sistema de corte da **JE Molduras**.

Transforma desenhos (DXF, SVG, JSON) em G-code do **Mach3** para cortar EPS e XPS
com fio quente. Funciona offline, no desktop (Windows e macOS) ou no navegador.

## Desenhar

A área branca é a **mesa da máquina em escala real**, com réguas em mm. Informe o tamanho
da sua em **Tamanho da mesa...**. A posição da peça na mesa é a posição do corte.

Em **Placa de isopor...** informe o tamanho da placa e a que distância do X0 Y0 ela está.
Ela aparece em azul, **nunca é cortada**, e o programa avisa se alguma peça passar dela. Se
você desenhar a placa como um retângulo em volta das peças, ele pergunta se é a placa antes
de gerar o corte.

As medidas aparecem enquanto você desenha, move ou redimensiona. Em vermelho, o tamanho
da peça; em verde, a distância até as peças vizinhas; em marrom, até a borda da mesa.
Marque **Todas as medidas** para ver o tamanho de todas as peças.

| Ferramenta | Tecla | Uso |
|---|---|---|
| Selecionar | V | Clique ou arraste uma caixa (Shift soma). Arraste para mover, use as alças para tamanho e giro |
| Vértices | N | Arraste pontos; duplo clique na linha cria um; Delete apaga |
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

## Uso rápido

1. Abra o desenho. No Windows, também dá para arrastar o arquivo sobre o `JEtracing.exe`.
2. Confira as medidas e os avisos.
3. Ajuste as abas **Corte** e **Máquina**.
4. Clique em **Gerar G-code** e confira a **simulação**.
5. Salve o `.tap` e carregue no Mach3.

Antes do primeiro corte real, rode o programa no Mach3 com o fio frio e sem material.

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

## Executar pelo código

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python jetracing-gui [arquivo]    # desktop
.venv/bin/python jetracing-web              # http://localhost:5001
.venv/bin/python -m pytest                # testes
```

A web só aceita acessos do próprio computador. Para liberar na rede:
`JETRACING_HOST=0.0.0.0`. Veja [docs/INSTALLATION.md](docs/INSTALLATION.md) e
[docs/WEB_DEPLOYMENT.md](docs/WEB_DEPLOYMENT.md).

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
