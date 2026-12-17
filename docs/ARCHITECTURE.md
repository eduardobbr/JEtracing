# Arquitetura

```
arquivo -> importers.load_drawing -> contornos (mm)
        -> core.toolpath.plan_job -> movimentos, avisos e estatísticas
        -> core.postprocessor.generate_gcode -> programa do Mach3
```

As interfaces (`ui/` e `web/`) só chamam essas três funções e desenham o resultado.
A simulação usa os mesmos movimentos que geram o G-code.

`plan_job` trabalha nesta ordem:

1. `prepare`: escala e posição na mesa.
2. `nesting.apply_kerf`: peças crescem e furos encolhem metade do kerf.
3. `nesting.build_tree`: define o que está dentro do quê.
4. `clearspace.crowded_pairs`: recusa contornos mais próximos que `min_gap`.
5. `tour.TourPlanner`: peças fechadas. Liga as peças por uma árvore de corredores e
   percorre o contorno dela, por isso o fio nunca cruza o próprio caminho.
   `planner.Planner`: alternativa em sequência, usada quando há linhas abertas, e corte
   com recuo em Z.
   `sheet.plan_cuts`: linhas abertas com uma placa definida; volta sempre por fora.
   `chain.ChainPlanner` (com `bridges.find_bridges`): liga peças vizinhas pelas quinas, com
   a menor soma de vãos, e corta uma no meio da outra. `toolpath` calcula as formas
   possíveis e fica com a de menor tempo. `finish.finish_moves` acrescenta a entrada e
   saída nas quinas, as pausas e a velocidade fora da placa.
6. `planner.violations`: conferência independente. Se algum trecho ficar a menos de
   `min_gap` de outro, o trajeto é descartado; sem alternativa, não há G-code.

`fill.fill_sheet` enche a placa antes disso, só com geometria: posições livres exatas
(placa menos o polígono de não encaixe de cada vizinha), peça por peça, e `lattice` procura
padrões repetidos. Vale a arrumação com mais peças.

Responsabilidades e restrições: [PLANNING.md](../PLANNING.md).
