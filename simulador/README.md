# Simulador do Vanguarda 44

Joga partidas inteiras com as regras do Livro de Regras e mostra quem vence. Serve para comparar: o cenário ficou mais justo? A arma nova ficou forte demais?

Precisa só do Python 3.9 ou mais novo. Não há nada para instalar.

## Como rodar

Na raiz do repositório:

```bash
python3 simulador/rodar.py                       # os 6 cenários do livro
python3 simulador/rodar.py defesa romper         # só os que você escolher
python3 simulador/rodar.py minilivros            # os 8 cenários dos mini-livros
python3 simulador/rodar.py prontas               # as duas forças prontas do livro
python3 simulador/rodar.py exercitos esquadroes  # compara exércitos e composições de esquadrão
python3 simulador/rodar.py tudo                  # tudo de uma vez (demora)
python3 simulador/rodar.py captura --narrar      # narra uma partida, dado a dado
```

Opções úteis:

| Opção | O que faz |
| --- | --- |
| `--partidas 400` | Joga mais partidas por plano. O padrão é 200. |
| `--estrutura secao` | Troca o tamanho da força: `secao`, `pelotao` ou `reforcado`. |
| `--reforcos 3` | Troca o número de Reforços do Atacante. |
| `--turnos 7` | Troca a duração do cenário. |
| `--regra smg_corpo_a_corpo=1` | Troca uma regra. Pode ser usada várias vezes. |
| `--semente 1000` | Sorteia outros dados. Com a mesma semente, o resultado se repete. |
| `--processos 2` | Usa menos processadores. |

## Como ler o resultado

`A` é o primeiro lado (o Atacante, nos cenários de ataque) e `B` é o outro. Os números são porcentagens de vitória.

Nos cenários de ataque, o Atacante joga com três planos: `cauteloso`, `assalto` (busca o Corpo a Corpo) e `corrida` (vai direto ao objetivo). A tabela mostra o plano que mais venceu. O arquivo salvo em `simulador/resultados/` guarda os três. Essa pasta não vai para o Git.

Com 200 partidas, uma diferença de até uns 7 pontos pode ser só sorte. Use `--partidas 1000` para decidir casos apertados.

## Como mudar uma regra

As regras mais testadas ficam no bloco `REGRAS`, no começo de `motor.py`. Todas aceitam `--regra nome=valor`, sem mexer no código. Alcance, dados, Teste de Dano e Teste de Ordem são as tabelas logo abaixo. Para jogar com as regras de antes de 29/12/2026, use `--regra municiador_atira=True --regra assalto_smg=False --regra 'airborne="turno"' --regra arame_encerra=False --regra aniquilar_vence=False --regra beira_livre=False --regra reagrupar_livre=True`. As de 29/12/2026 à tarde (4 homens por abertura, carga contra o andar inteiro, força destruída perde) voltam com `--regra homens_por_abertura=None --regra andar_inteiro=False --regra destruido_perde=False`. O resto fica nas funções com o nome da regra: `fire` (disparo), `charge` (Corpo a Corpo), `mortar` (morteiros), `order_test` (Teste de Ordem).

Quando uma regra mudar no livro, mude aqui também. O simulador não lê o `.tex`.

## Como mudar ou criar um cenário

Cada cenário é uma função em `cenarios.py`. Ela define o terreno, onde cada lado começa, a meta das unidades (`goal`), a duração (`maxturn`) e quem vence (`finish`). Para um cenário novo, copie o mais parecido, dê outro nome e inclua o nome e as forças na função `partidas_do`, em `rodar.py`.

Os Reforços de cada cenário do livro estão em `REFORCOS`, em `rodar.py`, e as forças de cada lado (exército, Qualidade de Tropa) em `partidas_do`. As composições de esquadrão estão em `SQ`, em `motor.py`.

## O que ele simplifica

- Cada unidade é um ponto na mesa, sem miniaturas individuais. Coesão, Ocupação Parcial e linhas de visão homem a homem não existem.
- Os terrenos são círculos. Não há andares nem escolha de janela: quem está numa casa atira com até 4 homens para qualquer lado, e o arco de 45° da HMG não é cobrado.
- Granadas, Bazooka, fumaça, Fogo Dividido e o desarme de minas não são usados. Os Engenheiros cortam arame e usam a Carga de Demolição, mas o resto do esquadrão não atira nessa ativação.
- No Caminho Seguro, a mesa é a do mapa do livro. Mudar uma cratera de lugar em poucos centímetros já mexe bastante no resultado, então leia os números dele com mais folga.
- O jogador automático escolhe a melhor jogada do momento, sem plano de longo prazo. Ele ataca pior que uma pessoa experiente.

Por isso, use os números para comparar duas versões de uma regra, e não como a chance real de vitória. A palavra final é de uma partida com gente de verdade.
