# Persistência e migrações

## Modelo

Os modelos SQLAlchemy ficam em `app/models.py`; engine, sessão e verificação da versão ficam em `app/db.py`. O catálogo mantém a identidade do produto por `(marketplace, external_id)`. Cada observação gera uma `Offer`, um registro de `PriceHistory` e o link observado em `AffiliateLink`. Publicações referenciam produto, canal e oferta, e aceitam uma chave de idempotência única. Marketplaces e canais são entidades próprias; categorias, campanhas, jobs de automação e estado de integrações também têm tabelas para as etapas seguintes.

`Product.price` e a URL continuam disponíveis para preservar os contratos atuais da API e do worker. `Integration.metadata_json` é apenas para metadados não sensíveis; segredos continuam em variáveis de ambiente/gerenciador e não devem ser persistidos nessa coluna.

## Migrações e banco existente

Após instalar `requirements.txt`, execute `alembic upgrade head` na raiz do projeto antes de iniciar API ou worker. A inicialização agora verifica a revisão do esquema e falha com instrução clara se houver migrações pendentes; não cria/atualiza tabelas silenciosamente.

As migrações `0001` e `0002` adotam as tabelas antigas `products` e `publications` se já existirem, preservam seus registros, criam as tabelas normalizadas, preenchem marketplaces/canais a partir dos valores legados e acrescentam chaves estrangeiras. Em banco vazio, o mesmo caminho cria o esquema do zero. Faça backup antes de aplicar migrations a dados de produção.

SQLite é o padrão local e ativa chaves estrangeiras na aplicação. PostgreSQL pode ser configurado com URL SQLAlchemy, por exemplo `postgresql+psycopg://usuario:senha@host:5432/promobot`; o driver psycopg está declarado em `requirements.txt`.

## Transações e duplicidade

O worker persiste uma observação completa em uma transação por oferta retornada. A identidade do produto é protegida por constraint única no banco, links repetidos na mesma observação são únicos e publicações são protegidas por chave idempotente. A concorrência entre múltiplos workers e retentativas de publicação ainda requerem desenho próprio antes de escalar o processamento.

## Retenção

Não há limpeza automática. `PriceHistory`, publicações e jobs devem ser mantidos até que a política de retenção seja definida com base em requisitos operacionais e de afiliados. Não apague histórico de preços usado para fundamentar alegações de desconto.
