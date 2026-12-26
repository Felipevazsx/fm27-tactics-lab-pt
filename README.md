# FM27 Tactics Lab PT

Versão em português do [FM27 Tactics Lab](https://github.com/lqf0624/fm-tactics-lab), de **lqf0624 e colaboradores**. O programa simula centenas de jogos com o motor do Football Manager 27 instalado no computador, para comparar táticas com números.

A base não é minha. Este repositório guarda o que mudei por cima dela, e o histórico separa as duas coisas: os commits `chore` trazem o código do autor, os `feat` e `perf` trazem as minhas mudanças. O último `feat` também atualiza a base para a v1216.

## O que mudei

- **Português:** interface traduzida e manual de uso.
- **Desempenho:** a gravação dos resultados travava a simulação. Com muitos jogos, passou de cerca de 10 para 85 por minuto no meu notebook.
- **Parada antecipada:** a comparação termina quando já há um vencedor claro, com o limite de O'Brien-Fleming.
- **Várias táticas por teste:** até oito, com os mesmos adversários e sementes.
- **Elenco ideal:** escala o melhor jogador para cada função da tática.
- **Telas novas:** temporada e acompanhamento ao vivo.
- **Iniciador:** abre o Lab em janela própria.

Os testes que fiz com ele estão no [laboratorio-tatico-fm27](https://github.com/Felipevazsx/laboratorio-tatico-fm27).

## O que falta para rodar

O repositório serve para ler o código e não roda sozinho. Ficaram de fora o motor e o adaptador nativo, o `catalog.json` e o `funcoes-atributos.json`, que têm dados do jogo. Para usar o programa pronto, baixe a [versão do autor](https://github.com/lqf0624/fm-tactics-lab/releases).

## Testes

Usei os testes do autor (v1216): 235 passam e 3 falham. Os 3 esperam até 256 processos em paralelo; aqui o limite é 16, de propósito, para não travar o computador.

## Licença

MIT, a mesma do original. Veja [LICENSE](LICENSE) e [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Sem ligação à Sports Interactive nem à SEGA.
