# PromoBot — base inicial

Projeto de automação de ofertas com coletores, pontuação, publicação no Telegram e API inicial de dashboard.

## Requisitos
- Python 3.11+
- Credenciais próprias e acesso aprovado aos programas oficiais de afiliados.

## Instalação
1. Crie e ative um ambiente virtual.
2. `pip install -r requirements.txt`
3. Copie `.env.example` para `.env` e preencha as credenciais.
4. Execute `alembic upgrade head` para criar/atualizar o esquema do banco.
5. Execute `python run_worker.py` para iniciar a coleta/publicação.
6. Em outro terminal, execute `python run_api.py` e abra `http://127.0.0.1:8000/docs`.

## Configuração e arquitetura
- `APP_ENV` aceita `development`, `test` ou `production`; por padrão, a API usa reload apenas em desenvolvimento.
- `LOG_LEVEL`, `API_HOST` e `API_PORT` controlam logging e bind da API.
- Logs da aplicação são emitidos em JSON para stdout/stderr.
- A configuração fica em `app/config.py`; erros comuns e logging compartilhado ficam em `app/core/`.
- Não coloque credenciais em `.env.example` nem em arquivos versionados. `.env` é local e ignorado pelo Git.
- Consulte `docs/decisoes-arquitetura.md` para limites e decisões desta etapa.
- O esquema é versionado com Alembic. API e worker recusam iniciar se as migrações estiverem pendentes.
- Para PostgreSQL, instale/execute um servidor e defina `DATABASE_URL`; SQLite continua como padrão local.

## Estado das integrações
- Shopee: usa a Open API de Afiliados GraphQL; credenciais, permissões, paginação e resposta real ainda precisam ser validadas com a conta.
- Mercado Livre: busca pública de anúncios implementada pela API documentada. A documentação atual informa que APIs de afiliados não estão disponíveis; por isso, resultados não entram no fluxo de publicação sem uma URL oficial autorizada para a conta em `MELI_AFFILIATE_URL_TEMPLATE`. Não use URL comum de anúncio como link afiliado.
- Amazon: coletor preparado para Creators API; exige conta Associates aceita, acesso aprovado, novas credenciais e Partner Tag brasileiro. As antigas chaves PA-API não são usadas.
- Telegram: publicação automática implementada.
- WhatsApp e Instagram: próximos adaptadores; usar APIs oficiais e respeitar permissões, políticas e limites.

Consulte `docs/integracoes-marketplaces.md` para detalhes e pendências de validação por marketplace.
Consulte `docs/motor-ofertas.md` para pesos, regras de republicação e interpretação da pontuação.
Pesos do motor podem ser configurados por `SCORE_WEIGHT_*` no `.env` e devem somar 100; o resultado e seus motivos ficam persistidos e são retornados pela API.

## Importante
A pontuação atual mede completude e qualidade básica dos dados. Ela **não comprova desconto**. Para classificar desconto real, será necessário armazenar histórico de preços confiável. O worker inicial também não deve ser considerado pronto para produção: faltam limites globais por dia, fila de tarefas, retentativas com backoff, autenticação do dashboard, testes e observabilidade.
