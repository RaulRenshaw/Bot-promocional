# Decisões de arquitetura — Etapa 1

## Organização adotada

A base já tinha separação inicial por API, coletores, publishers, serviços e persistência. Mantivemos os caminhos atuais para evitar migração de imports sem benefício nesta etapa. A infraestrutura compartilhada ficou em `app/core/`:

- `app/config.py`: configurações tipadas via ambiente e valores padrão seguros para desenvolvimento local.
- `app/core/errors.py`: códigos e tipos de erro da aplicação e integrações.
- `app/core/logging.py`: logging JSON compartilhado por API e worker.
- `app/collectors/`, `app/publishers/`, `app/services/`: integrações e regras de negócio existentes.
- `app/api/`: rotas HTTP.

Não foi criado frontend: ele ainda não existe e depende dos contratos da API. Persistência e banco também permanecem como estão até a Etapa 2.

## Ambientes e configuração

`APP_ENV` aceita `development`, `test` e `production`. `LOG_LEVEL`, `API_HOST` e `API_PORT` permitem ajustar execução. Em desenvolvimento, a API mantém reload habilitado; em `test` e `production`, o runner não ativa reload. Segredos e endpoints continuam configurados por variáveis de ambiente ou `.env` local, ignorado pelo Git. `.env.example` contém somente nomes e valores não sensíveis.

O valor padrão de `API_HOST` é `127.0.0.1`. Para produção, definir bind e execução conforme a infraestrutura implantada, sem expor a API administrativa antes de implementar autenticação e autorização.

## Erros e logs

Erros de transporte ou resposta inválida de Shopee/Telegram agora viram `IntegrationError` com código estável e sem incluir URL, token ou resposta remota na mensagem. O worker registra falhas em JSON com contexto mínimo. O stack trace original não é registrado pelo worker para evitar que exceções HTTP revelem URLs contendo credenciais.

## Fora do escopo desta etapa

Frontend, autenticação, autorização, fila, retentativas reais, limite diário efetivo, migrações, PostgreSQL e integrações novas ficam para etapas posteriores. O worker ainda publica ofertas automaticamente; não usar em operação real antes de implementar controles de pausa/aprovação e validar integrações com credenciais autorizadas.

## Mercado Livre

O coletor usa a busca de anúncios do marketplace para obter resultados públicos. A documentação atual de criação de aplicações informa que APIs de afiliados não estão disponíveis. Por esse motivo, a busca retorna `Offer` somente quando `MELI_AFFILIATE_URL_TEMPLATE` contém um formato oficial fornecido/autorizado para a conta e `{item_id}`. O coletor nunca converte o permalink de anúncio em link afiliado. Sem essa configuração, a integração não envia anúncios ao motor de pontuação/publicação.

Consulta oficial: [Itens e buscas](https://developers.mercadolivre.com.br/pt_br/servicos-gerenciamento-de-contatos/itens-e-buscas). Limite oficial de afiliados: [Criar aplicação](https://developers.mercadolivre.com.br/pt_br/publicacao-de-produtos/crie-uma-aplicacao-no-mercado-livre).
