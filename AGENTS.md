# PROMOBOT — INSTRUÇÕES DO PROJETO

## Contexto
O PromoBot automatiza pesquisa e avaliação de ofertas, geração de conteúdo, publicação em canais autorizados e acompanhamento de resultados.

## Tecnologias previstas
- Python e FastAPI
- SQLAlchemy e Alembic
- PostgreSQL
- Redis e Celery ou alternativa justificada
- React, Vite e TypeScript
- Docker e Docker Compose

## Regras
- Inspecionar a estrutura existente antes de implementar e preservar funcionalidades que funcionam.
- Usar somente APIs oficiais autorizadas; verificar documentação atual e não inventar endpoints ou permissões.
- Centralizar configurações, validar entradas, tratar erros e usar logs estruturados.
- Não versionar segredos ou `.env`; não registrar credenciais.
- Não inventar descontos, preços anteriores, avaliações ou resultados.
- Evitar duplicidades, respeitar limites e políticas das plataformas e consentimento dos usuários.
- Não declarar integração concluída sem evidência verificável.
- Fazer mudanças incrementais e documentar decisões e limitações.

## Processo
Antes de implementar, ler estas instruções, inspecionar o código, identificar impactos e apresentar um plano objetivo. Trabalhar no escopo solicitado e validar as mudanças. Ao concluir, listar arquivos, resultados de validação, configurações necessárias e pendências.
