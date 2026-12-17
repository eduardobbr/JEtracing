# Tarefas

## Concluídas em 2026-12-16

- [x] Corrigir círculos, arcos, bulge, unidades e JSON na web
- [x] Importador único com DXF completo, SVG e G-code
- [x] Trajeto para fio quente: desvio das peças, furos, kerf, entrada e saída
- [x] Pós-processador Mach3
- [x] Nova interface desktop e web com simulação
- [x] Testes automatizados e autoteste do executável
- [x] Corrigir o executável que não abria DXF (numpy fixado)
- [x] Renomear o sistema para JEtracing (JE Molduras)
- [x] Editor de desenho 2D no desktop
- [x] Aplicar a logo da JE Molduras
- [x] Acelerar o cálculo de rotas (150 peças: de 56 s para 6 s)
- [x] Refazer a área de desenho: mesa em escala, réguas, cotas, imã, alças e novas ferramentas
- [x] Abrir desenhos .dc1
- [x] Conferir visualmente a janela desktop
- [x] Fio nunca repassa (distância mínima ajustável) nem atravessa peças, com conferência independente

## Pendentes

- [ ] Ferramentas de desenho na versão web
- [ ] Vetorizar imagens (autotrace), peças 3D e asas em 4 eixos
- [ ] Estender linhas até outra

- [ ] Rodar o workflow e testar os executáveis em Windows 7, 10 e 11 reais
- [ ] Validar o G-code no Mach3 da máquina (fio frio, depois em sobra)
- [x] Eixos da máquina confirmados: só X e Y (2026-12-17); duas torres (XYUV) não é suportado
- [ ] Receber o restante da lista de requisitos, cortada em "O tratamento..."

- [x] Peças encaixadas com vãos de ~1 mm: modo cuidadoso troca a entrada; mensagens de espaço mais claras (2026-12-16)
- [x] Placa de isopor, curva livre e curvar lado (2026-12-16)
- [x] Ferramenta Cortar placa: divide de borda a borda e volta por fora (2026-12-16)
- [x] Sancas prontas por modelo e medida (2026-12-16)
- [x] Lápis à mão livre e botão Cortar com simulação (2026-12-16)
- [x] Curvas pareciam onduladas na tela por causa do arredondamento de pixels (2026-12-17)
- [x] Programa abre sem placa; a do trabalho anterior não reaparece (2026-12-17)
- [x] Caminho mais rápido: corte em corrente, entrada e saída nas quinas, pausa, velocidade só fora do isopor (2026-12-17)
- [x] Soltar a peça: avanço com pausa, entrada e saída afastadas, saída rápida, micro-pontes; simulador no tempo real (2026-12-17)
- [x] Preencher a placa com o máximo de peças (2026-12-17)
- [x] Catálogo Modelos com 72 peças para obra, em 7 abas (2026-12-17)

## Descoberto durante o trabalho

- [ ] Peças encostadas: cortar o lado em comum uma vez só (hoje são recusadas)
- [ ] Guardar a placa junto com o desenho JSON; hoje ela é esquecida ao fechar o programa

- [ ] Muitas linhas abertas próximas às vezes não têm trajeto em sequência; hoje o G-code é recusado
- [ ] DC1: círculos, textos e outros tipos ainda não decodificados (faltam arquivos de exemplo)
- [ ] Decidir se o `cad_to_gcode.py` da raiz (antigo e quebrado) pode ser removido
- [ ] Revisar `docs/DESIGN.md`, `docs/DESKTOP_VS_WEB.md` e `PRPs/`, que descrevem a versão 1
- [ ] Renomear a pasta local e o repositório do GitHub, se desejado
