# Guia do time: desenvolvimento assistido por IA com estas skills

Para devs, revisores, QA e líderes que trabalham ao lado de agentes de código que usam este repositório.
Inglês: `TEAM-GUIDE.md`. Agentes leem `../START.md`.

## 1. A ideia em cinco linhas

1. O agente escreve a maior parte do código; as pessoas decidem o que construir, aprovam o plano e
   aceitam a prova.
2. Toda tarefa passa pelos mesmos portões (G0 a G8). O tamanho e o risco da tarefa decidem quais
   portões rodam, por script, não por humor.
3. Nada está "pronto" sem evidência que você consiga abrir: um script que confere o ambiente real, um
   print, um teste que falha sem a correção.
4. Quem escreveu o código nunca o aprova: um agente separado revisa, outro usa o build como cliente, e
   uma pessoa dá o OK final.
5. Todo bug vira teste, e todo defeito que um revisor humano acha vira uma linha da rubrica de revisão,
   para o mesmo erro ser pego mais cedo da próxima vez.

## 2. O caminho de uma tarefa

Núcleo: 45 skills em 7 famílias: workflow 17, quality 6, design 2, security 7, architecture 6, infrastructure 4, communication 3. Os portões escolhem quais rodam; ninguém precisa conhecer todas no primeiro dia.

Duas pistas. Trabalho pequeno do dia a dia (um modal, um formulário, um ajuste de até um dia) passa
pela `fast-lane`: mapa de impacto curto, mudança mínima, os comandos do CI na área, checklist de 10
itens, PR pequeno. Qualquer gatilho (vulnerabilidade, versão de API externa, migração de dados, auth,
pagamento, dado pessoal, infra, dependência nova, requisito ambíguo, mudança grande) leva a tarefa
para a pista lenta, a `deliver-task`, o caminho abaixo. O `START.md` tem a tabela de decisão.

| Passo | O que acontece | Quem decide | O que você vê |
|---|---|---|---|
| Entrada | A tarefa, de qualquer fonte (card, chat, reunião), vira um brief de 10 campos; tarefa vaga ganha descoberta no repositório e nos PRs recentes, e perguntas | o dono aprova o brief | a descrição do card, reescrita |
| Portões escolhidos | Tamanho S, M ou L e risco R0 a R3 escolhem os portões | a tabela de portões; o dono vê a lista | uma lista de portões no card |
| Linha de chegada (G0) | O objetivo escrito como script que confere o ambiente real | o dono | o script e a primeira execução vermelha |
| Impacto e spec (G1, G2) | Cada consumidor do que muda; cenários em Dado/Quando/Então | o dono aprova a spec | a matriz e os cenários |
| Design (G3) | Só telas: três protótipos HTML, o dono escolhe; a escolhida vira um canvas anotado (toda tela e estado, notas para quem codifica), um painel de usabilidade com três avaliadores baratos o revisa; a aprovação congela o canvas | o dono | o canvas aprovado, a matriz de cobertura e o relatório do painel |
| Testes e código (G4, G5) | Testes vermelhos primeiro, código mínimo, código limpo com tudo verde; a catraca de qualidade diz que nenhuma métrica piorou | o agente | o diff do PR e `ratchet: ok` |
| Instalação e cliente (G6) | Um build é instalado no alvo e provado lá; um agente separado usa como usuário | a evidência | o recibo da instalação e prints por passo |
| Revisão (G7) | Revisores independentes pelo risco, segurança no R3 | os achados | o registro da revisão |
| Entrega (G8) | PR, card, CI, vigia do PR até o merge, smoke depois do merge | o dono nos pontos de OK | o PR e o relatório |

## 3. O que muda para cada papel

**Dev.** Você escreve menos código repetitivo e mais briefs, cenários e revisões. Seus PRs ficam
menores: uma tarefa, um PR, nascido pronto para revisão. Quando o agente faz uma pergunta no brief, ele
está perguntando sobre uma regra de negócio que ninguém escreveu: responda ali, não num chat que se perde.

**Revisor.** Você recebe PRs que já passaram por revisão independente e por um cliente simulado. Revise
as decisões, não a formatação: o corpo do PR lista "Decisões a confirmar". Um defeito que você acha e o
agente deixou passar vira linha da rubrica; avise o dono para ela entrar. Ao revisar o PR de um júnior
com ajuda do agente, ele redige a devolutiva (o que acontece, por que importa, como corrigir, como
conferir); você envia.

**QA.** Todo card que volta de você é registrado com a causa e o portão que deveria ter pego. O script
de teste que o agente deixa no card é o que ele rodou; rode no seu ambiente.
O plano de teste de cada tarefa R2 e R3 vem do `test-strategy` (tipos por risco, quarentena com
prazo); leia no spec e peça o tipo que faltar.

**Líder.** Você define o perfil: comandos, pontos de OK, limites (PRs abertos por pessoa, custo por
tarefa, dias que um PR pode esperar). Os limites são números; o agente para neles e pergunta.
O custo de recurso novo chega como tabela do `capacity-and-cost` (preço com fonte e data), e a ordem
e o prazo de cada vulnerabilidade, do `vulnerability-management` (nível e SLA); você aprova o
orçamento e cada exceção.

**Todo mundo que escreve.** Todo texto que o agente redige para uma pessoa (PR, atualização de card,
comentário de review, apontamento de horas, status, e-mail, chat, má notícia, pedido) tem forma fixa
(`work-communication`) e frases curtas, ativas, com o ponto primeiro (`clear-writing`, regras da casa
a partir do ASD-STE100 e do Smart Brevity). O seu texto passa pela mesma conferência: o Vale com o estilo da casa.
O agente redige; você envia.

## 4. Regras que protegem o time

- **Trabalho em andamento tem teto.** No limite de PRs abertos do perfil, a próxima ação é o PR mais
  antigo, não uma tarefa nova. PR parado deriva; o script de deriva mede isso todo dia.
- **Atualizar cedo, e conferir só o que mudou.** A branch é atualizada enquanto o conflito é pequeno;
  depois da atualização, só o que ela tocou é conferido de novo.
- **Push em PR em revisão avisa o revisor antes.**
- **Todo ambiente tem toda chave de configuração** que a mudança lê, conferida por script antes do PR.
- **Mesclado não é funcionando.** Smoke em cada ambiente que a QA usa, no dia do deploy.
- **A qualidade só sobe.** Nenhuma métrica pode piorar num PR (o portão de catraca).
- **Custo tem teto por tarefa.** Em 80% o agente avisa; em 100% ele para e pergunta.
- **Processo repetido três vezes vira script.** O julgamento fica para as decisões.
- **A barreira é o servidor.** Os hooks locais de pre-commit (gitleaks, o gate do perfil) e os
  scanners maduros pegam o erro cedo; proteção de branch e status check obrigatório
  no servidor param o que passar deles. O líder liga os dois antes do primeiro PR de agente.

## 5. O que uma pessoa sempre aprova

O perfil lista os pontos de OK. O padrão: a spec, o pacote de saída (push, PR, comentário no tracker,
mensagens ao time), o merge de mudanças R3, o deploy em produção, tags e versões, e qualquer coisa
destrutiva. O agente espera no estado `awaiting owner OK` e pega a próxima tarefa; nunca segue sem o OK.

## 6. Como começar num projeto

1. Copie `profiles/_template/minimal.md` para `.agent/profile.md` e preencha as 8 linhas obrigatórias.
2. Instale as skills (`README.pt-BR.md`, Início rápido).
3. Dê ao agente uma primeira tarefa pequena: "entrega esta tarefa: ...". Leia a lista de portões, a
   matriz e a linha de chegada antes do primeiro commit. Corrija o perfil onde ele chutou.
4. Depois de 3 tarefas, compare estimado e real em `records.deliveries` e ajuste os limites.

## 7. Glossário

| Termo | Significado |
|---|---|
| Portão | um ponto de controle com evidência; sem evidência, sem próximo portão |
| Linha de chegada | o objetivo como script que observa o ambiente real |
| Matriz | o arquivo por tarefa com cada requisito, sua prova e sua evidência |
| Dono | a pessoa que aprova nos pontos de OK |
| Condutor | o agente que conduz a tarefa e mantém o julgamento final |
| Catraca | um portão que falha quando qualquer métrica de qualidade piora |
| Deriva | quanto uma branch ficou para trás da base, e quais arquivos agora conflitam |
