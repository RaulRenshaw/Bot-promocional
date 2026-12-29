# Etapa 0 — Auditoria e preparação

Data da auditoria: 2026-12-29

## Escopo e estado encontrado

A pasta contém uma base inicial Python com FastAPI, SQLAlchemy, um worker em loop, adaptador de coleta Shopee, adaptadores vazios para Amazon e Mercado Livre e publicação Telegram. Há SQLite local (`promobot.db`) e ambiente virtual local; ambos ficam fora do Git. O arquivo legado `botNovo.py` citado no planejamento não está presente nesta pasta, então não foi possível comparar ou confirmar a migração.

## O que existe hoje

- `run_api.py` inicia Uvicorn em `127.0.0.1:8000`; a API expõe `/health`, resumo e listagem de produtos.
- `run_worker.py` inicializa tabelas e consulta em loop nos horários configurados.
- `ShopeeCollector` faz uma requisição GraphQL assinada, com limite fixo de 20 resultados por busca; não há paginação configurável nem validação de credenciais/resposta real nesta auditoria.
- Amazon e Mercado Livre retornam listas vazias; são esqueletos, não integrações.
- `publish_photo` chama Telegram `sendPhoto` ou `sendMessage` e verifica o resultado HTTP e o campo `ok`.
- SQLAlchemy define `Product` e `Publication`, com unicidade por marketplace e ID externo. A inicialização usa `create_all`, sem Alembic ou migrações.
- A pontuação mede preenchimento básico dos dados. Ela não mede competitividade nem histórico de preços e não comprova desconto.

## Lacunas e riscos técnicos

1. O worker publica automaticamente cada oferta inédita que supera a pontuação. Não há aprovação humana, pausa global/canal, limite diário efetivo ou idempotência de publicação. `MAX_POSTS_PER_DAY` existe na configuração, mas não é aplicado.
2. `Publication` não tem chave de idempotência nem restrição de unicidade. Em concorrência ou falha parcial, não há garantia contra duplicação.
3. O worker captura erros de coletor/publicação e usa `print`; faltam logging estruturado, correlação, métricas e alertas.
4. As tabelas não têm migrações. A sessão/commit ocorre dentro do processamento de ofertas aprovadas; produtos rejeitados podem não ser persistidos se nenhum commit posterior ocorrer no ciclo.
5. `/dashboard/summary` e `/dashboard/products` não têm autenticação. A lista inclui links de afiliado. O bind atual é localhost, mas a proteção precisa existir antes de exposição em rede.
6. `/health` responde sem verificar conexão com o banco ou dependências.
7. Não há testes no projeto, nem frontend, Docker, fila persistente, retentativas com backoff, histórico de preços ou fluxo de administração.
8. A lista de dependências usa intervalos amplos, sem lockfile. `apscheduler` está listado, mas o worker usa `time.sleep` e não o importa.
9. Credenciais reais devem permanecer somente em `.env`/gerenciador. O `.env.example` foi sanitizado antes do primeiro commit; recomenda-se revogar e substituir o token que havia sido colocado nele. Nenhuma credencial foi copiada para o relatório.

## Integrações e dependências de acesso

- **Shopee:** código presente; precisa de credenciais válidas do programa, confirmação de autorização/contrato e teste controlado de resposta atual. Nenhuma chamada real foi feita.
- **Telegram:** cliente de publicação presente; exige token e destino autorizados. Nenhuma mensagem foi enviada.
- **Mercado Livre:** sem implementação; confirmar programa, credenciais e mecanismo oficial de afiliado disponível à conta.
- **Amazon:** sem implementação; confirmar elegibilidade e acesso à API oficial de afiliados.
- **WhatsApp e Instagram:** não há código; avaliar APIs oficiais, requisitos de conta, permissões, opt-in e formatos antes de planejar implementação.

## Próximos passos recomendados

1. Confirmar se existe uma cópia de `botNovo.py` fora desta pasta e comparar seu comportamento antes de qualquer migração.
2. Revogar/substituir o token Telegram que foi exposto no exemplo e conferir os segredos configurados localmente sem os registrar no Git.
3. Antes de operar o worker, colocar controles de pausa e aprovação, aplicar o limite diário, e tornar persistência/idempotência explícitas.
4. Criar testes básicos para scoring, persistência, deduplicação e publicação simulada, sem usar mocks no caminho de produção.
5. Só então iniciar a Etapa 1 em mudanças pequenas, organizando módulos e configurações sem mover arquivos sem necessidade.
6. Para etapas de integrações, verificar documentação e permissões oficiais atuais com a conta autorizada; registrar evidência antes de declarar conclusão.

## Validação desta auditoria

Foi feita inspeção estática dos arquivos e configuração presentes. Não foram executados testes, não foram feitas chamadas a marketplaces ou Telegram e não foram alterados fluxos de aplicação. A Etapa 0 pode ser considerada documentada, com a ressalva de que a análise do `botNovo.py` e a validação de credenciais continuam pendentes por ausência do arquivo e por não haver execução autenticada.
