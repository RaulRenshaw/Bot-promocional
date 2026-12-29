# PromoBot --- Planejamento completo para o Codex

## 1. Visão do produto

O PromoBot será uma plataforma de automação de marketing de afiliados. O
sistema deverá pesquisar produtos em marketplaces, identificar
oportunidades, gerar conteúdo, publicar nos canais configurados e
acompanhar resultados.

**Objetivo:** automatizar o fluxo desde a descoberta da oferta até a
publicação e o monitoramento, sem depender de intervenção manual nas
operações normais.

### Marketplaces

-   Shopee
-   Mercado Livre
-   Amazon

### Canais

-   Telegram
-   WhatsApp
-   Instagram

### Tecnologias previstas

-   Backend: Python, FastAPI, SQLAlchemy e Alembic.
-   Banco: PostgreSQL.
-   Processamento assíncrono: Redis e Celery, ou alternativa
    justificada.
-   Frontend: React, Vite e TypeScript.
-   Infraestrutura: Docker e Docker Compose.

As integrações devem utilizar APIs oficiais e respeitar permissões,
limites e políticas de cada plataforma. Não inventar endpoints,
parâmetros ou funcionalidades.

## 2. Fluxo operacional

1.  O agendador inicia uma coleta.
2.  Os coletores consultam os marketplaces.
3.  Os produtos são normalizados.
4.  Dados, preços e links são validados.
5.  O motor calcula a pontuação das ofertas.
6.  Ofertas aprovadas seguem para geração de conteúdo.
7.  O conteúdo é adaptado a cada canal.
8.  As publicações são enviadas aos canais habilitados.
9.  Resultados e erros são registrados.
10. O sistema monitora resultados e agenda novas execuções.

A frequência de coleta deve ser independente da frequência de
publicação.

------------------------------------------------------------------------

# 3. Etapas de implementação

## Etapa 0 --- Auditoria e preparação

**Objetivo:** compreender o projeto existente antes de modificá-lo.

### Contexto

Existe um `botNovo.py` com publicação manual no Telegram e coleta
automática da Shopee. Também existe uma estrutura inicial do PromoBot. A
implementação deve aproveitar o que funciona, em vez de reescrever tudo
sem necessidade.

### Tarefas

1.  Analisar todos os arquivos existentes.
2.  Identificar dependências e versões.
3.  Verificar o funcionamento das integrações atuais.
4.  Identificar problemas de segurança e credenciais expostas.
5.  Identificar código duplicado ou incompleto.
6.  Documentar a arquitetura atual.
7.  Propor um plano de evolução incremental.

### Critérios de aceite

-   Estado atual documentado.
-   Dependências e integrações identificadas.
-   Nenhuma credencial exposta.
-   Plano técnico atualizado.
-   Nenhuma funcionalidade removida sem justificativa.

## Etapa 1 --- Arquitetura e organização

**Objetivo:** organizar o sistema em módulos com responsabilidades
claras.

### Estrutura de referência

``` text
promobot/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   ├── collectors/
│   │   ├── publishers/
│   │   ├── scheduler/
│   │   └── integrations/
│   ├── tests/
│   └── main.py
├── frontend/
│   └── src/
├── infrastructure/
├── docs/
├── .env.example
├── docker-compose.yml
└── README.md
```

A estrutura é uma referência. O Codex deve primeiro inspecionar o
repositório e adaptar a organização sem mover arquivos
desnecessariamente.

### Tarefas

-   Separar responsabilidades por módulos.
-   Centralizar configurações e variáveis de ambiente.
-   Padronizar tratamento de erros.
-   Configurar logging estruturado.
-   Separar ambientes de desenvolvimento, teste e produção.
-   Documentar decisões arquiteturais.
-   Preservar compatibilidade com funcionalidades existentes.

### Critérios de aceite

-   Imports e inicialização funcionando.
-   Configurações centralizadas.
-   Backend e frontend organizados.
-   Testes básicos executando.
-   Documentação atualizada.

## Etapa 2 --- Banco de dados e persistência

**Objetivo:** substituir o histórico simples em JSON por persistência
confiável.

### Tecnologias

PostgreSQL, SQLAlchemy e Alembic.

### Entidades previstas

  Entidade        Responsabilidade
  --------------- ---------------------------------------
  Product         Cadastro e dados normalizados
  Offer           Oferta encontrada em marketplace
  Marketplace     Origem da oferta
  AffiliateLink   Link de afiliado e validação
  Channel         Canal de distribuição
  Publication     Histórico e status das publicações
  Campaign        Agrupamento de publicações
  Category        Classificação de produtos
  PriceHistory    Histórico de preços
  AutomationJob   Execuções automáticas
  Integration     Estado e configuração das integrações

### Tarefas

1.  Criar modelos e relacionamentos.
2.  Criar migrations com Alembic.
3.  Implementar repositórios.
4.  Implementar transações e integridade referencial.
5.  Criar controle de duplicidade.
6.  Armazenar histórico de preços e publicações.
7.  Criar índices para consultas frequentes.
8.  Planejar retenção e limpeza de dados.

### Critérios de aceite

-   Migrations executam em banco limpo.
-   Produtos e ofertas podem ser persistidos e consultados.
-   Histórico permanece após reinicialização.
-   Duplicidades são controladas no banco.
-   Testes de persistência passam.

## Etapa 3 --- Integração com marketplaces

**Objetivo:** coletar produtos e ofertas das três lojas por integrações
autorizadas.

### Shopee

-   Aproveitar e revisar o código existente.
-   Autenticar com credenciais do programa de afiliados.
-   Pesquisar por palavras-chave.
-   Implementar paginação quando suportada.
-   Coletar nome, preço, imagem e identificadores disponíveis.
-   Obter link de afiliado.
-   Tratar erros, limites e indisponibilidade.

### Mercado Livre

-   Verificar APIs oficiais e requisitos atuais do programa de
    afiliados.
-   Implementar pesquisa conforme permissões disponíveis.
-   Coletar preço, imagem e identificadores permitidos.
-   Gerar ou associar links de afiliado conforme acesso autorizado.
-   Documentar limitações.

### Amazon

-   Verificar elegibilidade, documentação e acesso à API oficial de
    afiliados.
-   Implementar pesquisa e coleta dos campos autorizados.
-   Obter links pelos mecanismos permitidos.
-   Respeitar requisitos de atualização e exibição dos dados.

### Contrato comum

Os coletores devem expor uma interface comum, adaptada às capacidades
reais de cada plataforma. Não presumir que todos os marketplaces
oferecem os mesmos campos ou operações.

``` python
class MarketplaceCollector:
    def search_products(self, keyword: str):
        raise NotImplementedError

    def normalize_product(self, raw_product: dict):
        raise NotImplementedError

    def generate_affiliate_link(self, product):
        raise NotImplementedError
```

### Critérios de aceite

-   Cada coletor pode ser testado isoladamente.
-   Produtos são normalizados para um modelo comum.
-   Falha em um marketplace não interrompe os demais.
-   Links são obtidos por mecanismo autorizado.
-   Dados são persistidos.
-   Mocks são usados somente em testes, nunca como integração de
    produção.
-   Credenciais e limitações estão documentadas.

## Etapa 4 --- Motor inteligente de ofertas

**Objetivo:** selecionar oportunidades com critérios verificáveis, em
vez de publicar o primeiro produto encontrado.

### Pontuação inicial sugerida

  Critério                      Peso inicial
  --------------------------- --------------
  Competitividade do preço                30
  Histórico de preço                      25
  Relevância da categoria                 15
  Qualidade dos dados                     10
  Disponibilidade da oferta               10
  Histórico de publicação                 10
  **Total**                          **100**

Os pesos devem ser configuráveis e calibrados com dados reais. Não
declarar desconto ou preço anterior sem evidência confiável.

### Regras

-   Bloquear produtos e ofertas duplicados.
-   Evitar republicações em intervalos configuráveis.
-   Detectar mudanças relevantes de preço.
-   Rejeitar links inválidos ou dados essenciais ausentes.
-   Considerar categoria e preferências de publicação.
-   Priorizar ofertas com maior pontuação.
-   Registrar motivos de aprovação e rejeição.
-   Permitir ajustes dos pesos pelo painel.

### Critérios de aceite

-   Pontuação reproduzível e explicável.
-   Critérios configuráveis.
-   Motivos de aprovação e rejeição registrados.
-   Duplicidades bloqueadas.
-   Histórico de preços consultável.
-   Testes unitários cobrindo regras e casos-limite.

## Etapa 5 --- Geração automática de conteúdo

**Objetivo:** transformar dados verificados em publicações adequadas a
cada canal.

### Conteúdo esperado

1.  Título comercial.
2.  Descrição objetiva.
3.  Preço e moeda.
4.  Desconto somente quando comprovado.
5.  Chamada para ação.
6.  Link de afiliado.
7.  Aviso claro de que o link pode gerar comissão.
8.  Imagem de publicação.

### Tarefas

-   Criar serviço de geração de texto.
-   Criar templates por marketplace e categoria.
-   Criar composição de imagens com identidade visual consistente.
-   Integrar IA somente se houver provedor configurado.
-   Validar conteúdo antes da publicação.
-   Criar fallback por templates se a IA falhar.
-   Não inventar características, avaliações, descontos, urgência ou
    benefícios.
-   Adaptar tamanho e formato por canal.

### Critérios de aceite

-   Conteúdo gerado sem intervenção manual.
-   Imagens com dimensões e formatos adequados.
-   Preços e links correspondem aos dados armazenados.
-   Aviso de afiliado incluído.
-   Fallback funcional.
-   Conteúdo inválido não é publicado.

## Etapa 6 --- Distribuição automática

**Objetivo:** publicar ofertas nos canais habilitados.

### Telegram

-   Usar Telegram Bot API.
-   Suportar canais e grupos configurados.
-   Publicar texto e imagem.
-   Registrar identificador e resultado da mensagem.

### WhatsApp

-   Usar WhatsApp Business Cloud API ou integração oficial autorizada.
-   Verificar regras de opt-in, templates, janelas de atendimento e
    políticas aplicáveis.
-   Não automatizar disparos para contatos sem consentimento.

### Instagram

-   Usar Instagram Graph API e conta profissional elegível.
-   Verificar permissões e formatos suportados.
-   Publicar somente nos formatos autorizados.

### Requisitos comuns

-   Configuração independente por canal.
-   Adaptação do conteúdo por plataforma.
-   Fila persistente de publicação.
-   Retentativas com backoff e limite.
-   Registro de sucesso e falha.
-   Idempotência para evitar duplicidade.
-   Respeito aos limites e políticas.

### Critérios de aceite

-   Cada canal testado isoladamente.
-   Falha em um canal não impede os demais.
-   Status e identificadores registrados.
-   Retentativas não duplicam publicações.
-   Integrações reais testadas com contas autorizadas.

## Etapa 7 --- Agendador inteligente

**Objetivo:** decidir quando coletar e quando publicar, de forma
independente.

### Regras

-   Executar coletas em intervalos configuráveis.
-   Avaliar ofertas novas e alterações de preço.
-   Publicar somente ofertas aprovadas.
-   Respeitar limites por canal e categoria.
-   Evitar concentração excessiva de publicações.
-   Reagendar tarefas quando um canal estiver indisponível.
-   Reduzir publicações quando não houver ofertas adequadas.
-   Priorizar ofertas de maior pontuação.
-   Persistir tarefas para recuperação após reinicialização.

### Comportamentos

  Situação                   Comportamento
  -------------------------- -----------------------------
  Nenhuma oferta aprovada    Não publicar
  Poucas ofertas aprovadas   Publicar gradualmente
  Muitas ofertas aprovadas   Priorizar as melhores
  Canal indisponível         Reagendar conforme política
  Oferta duplicada           Bloquear
  Preço alterado             Reavaliar

### Critérios de aceite

-   Coleta e publicação possuem agendas separadas.
-   Controle de concorrência implementado.
-   Limites configuráveis por canal.
-   Tarefas persistentes e recuperáveis.
-   Nenhuma publicação ocorre fora das regras configuradas.

## Etapa 8 --- Dashboard administrativo

**Objetivo:** disponibilizar interface web para acompanhar e controlar o
PromoBot.

### Tecnologias

React, Vite e TypeScript.

### Páginas

1.  Visão geral.
2.  Produtos.
3.  Ofertas.
4.  Publicações.
5.  Agendamentos.
6.  Marketplaces.
7.  Analytics.
8.  Configurações.

### Indicadores

-   Produtos encontrados.
-   Ofertas aprovadas e descartadas.
-   Publicações realizadas e com erro.
-   Produtos por marketplace.
-   Publicações por canal.
-   Cliques e conversões, quando houver dados reais disponíveis.

### Tarefas

-   Implementar autenticação administrativa.
-   Criar componentes reutilizáveis.
-   Integrar páginas à API.
-   Implementar filtros, paginação e busca.
-   Criar estados de carregamento, vazio e erro.
-   Criar formulários de configuração e validação.
-   Implementar layout responsivo e tema escuro.

### Critérios de aceite

-   Dashboard usa dados reais do backend.
-   Endpoints administrativos protegidos.
-   Operações CRUD funcionam.
-   Interface responsiva.
-   Erros da API são apresentados claramente.
-   Testes relevantes passam.

## Etapa 9 --- Monitoramento, segurança e produção

**Objetivo:** manter o sistema operando continuamente e com segurança.

### Tarefas

1.  Implementar logs estruturados e identificadores de correlação.
2.  Criar health checks para API, banco, fila e integrações.
3.  Criar alertas para falhas repetidas.
4.  Proteger endpoints administrativos.
5.  Implementar autenticação e autorização.
6.  Armazenar segredos em variáveis de ambiente ou gerenciador
    apropriado.
7.  Não registrar tokens, senhas ou dados sensíveis.
8.  Criar backups e testar restauração.
9.  Criar Dockerfiles e Docker Compose.
10. Configurar ambiente de produção.
11. Implementar recuperação de tarefas.
12. Criar testes de integração e carga proporcionais ao uso.

### Critérios de aceite

-   Serviços possuem health checks.
-   Segredos não estão no repositório.
-   Backups e restauração documentados e testados.
-   Falhas são observáveis.
-   Serviços reiniciam de forma controlada.
-   Deploy documentado e reproduzível.

## Etapa 10 --- Analytics e otimização

**Objetivo:** melhorar seleção e distribuição com base em resultados
reais.

### Funcionalidades

-   Analisar desempenho por categoria.
-   Analisar horários de publicação.
-   Medir cliques por link quando houver rastreamento permitido.
-   Medir conversões e comissões somente quando os programas fornecerem
    esses dados.
-   Identificar produtos com maior interesse.
-   Ajustar critérios de pontuação com base em evidências.
-   Gerar relatórios periódicos.

### Critérios de aceite

-   Métricas possuem definição e origem documentadas.
-   Cliques, conversões e vendas não são confundidos.
-   Dados ausentes são apresentados como indisponíveis, não inventados.
-   Relatórios filtráveis por período, canal e marketplace.

------------------------------------------------------------------------

# 4. AGENTS.md --- instruções permanentes para o Codex

Criar `AGENTS.md` na raiz do projeto com o conteúdo abaixo.

``` markdown
# PROMOBOT — INSTRUÇÕES DO PROJETO

## Contexto
O PromoBot é uma plataforma de automação de ofertas e marketing de afiliados. Deve pesquisar produtos, avaliar oportunidades, gerar conteúdo, publicar em canais autorizados e acompanhar resultados.

## Objetivo
Construir uma aplicação modular, escalável, segura e preparada para operação contínua.

## Tecnologias previstas
- Python e FastAPI
- SQLAlchemy e Alembic
- PostgreSQL
- Redis e Celery ou alternativa justificada
- React, Vite e TypeScript
- Docker e Docker Compose

## Integrações
Marketplaces:
- Shopee Affiliate API
- Mercado Livre e programa de afiliados, conforme acesso disponível
- Amazon Associates e API oficial disponível

Canais:
- Telegram Bot API
- WhatsApp Business Cloud API
- Instagram Graph API

Utilizar somente APIs e mecanismos oficiais autorizados. Verificar documentação atual antes de implementar. Não inventar endpoints, permissões ou campos.

## Regras arquiteturais
- Separar responsabilidades por módulos.
- Centralizar configurações.
- Utilizar tipagem e validação.
- Implementar tratamento de erros.
- Utilizar logs estruturados.
- Evitar código duplicado.
- Criar testes automatizados.
- Documentar decisões relevantes.
- Preservar funcionalidades existentes quando possível.

## Motor de ofertas
- Pontuação configurável de 0 a 100.
- Critérios iniciais: preço, histórico, relevância, qualidade dos dados, disponibilidade e histórico de publicação.
- Não inventar descontos ou preços anteriores.
- Bloquear duplicidades e links inválidos.
- Registrar motivos de aprovação e rejeição.

## Automação
- Coletar, avaliar, gerar conteúdo e publicar automaticamente.
- Separar frequência de coleta e publicação.
- Persistir tarefas.
- Recuperar tarefas após falhas.
- Respeitar limites e políticas dos canais.
- Evitar publicações duplicadas.

## Dashboard
- Visão geral
- Produtos
- Ofertas
- Publicações
- Agendamentos
- Marketplaces
- Analytics
- Configurações

O dashboard deve consumir dados reais do backend.

## Segurança
- Segredos somente em variáveis de ambiente ou gerenciador apropriado.
- Nunca versionar `.env`.
- Proteger endpoints administrativos.
- Validar entradas.
- Não registrar credenciais nos logs.
- Respeitar consentimento e políticas das plataformas.

## Processo obrigatório
Antes de implementar:
1. Ler estas instruções.
2. Inspecionar a estrutura e o código existente.
3. Identificar dependências e impactos.
4. Apresentar plano objetivo.

Durante a implementação:
1. Trabalhar na etapa solicitada.
2. Evitar alterações fora do escopo.
3. Não antecipar etapas sem necessidade.
4. Não usar mocks em funcionalidades de produção.
5. Criar testes.
6. Não substituir tecnologias sem justificativa.

Ao concluir:
1. Executar testes e corrigir falhas.
2. Listar arquivos criados e modificados.
3. Informar o que foi implementado.
4. Informar testes e resultados.
5. Informar configurações e variáveis necessárias.
6. Listar pendências e limitações.
7. Atualizar documentação.

Nunca declarar uma integração concluída sem evidência verificável.

## Diretriz principal
Priorizar confiabilidade, segurança, manutenção e automação real acima da velocidade de implementação.
```

------------------------------------------------------------------------

# 5. Prompt padrão para executar cada etapa no Codex

Copiar o modelo e substituir os campos entre colchetes.

``` text
Leia integralmente o AGENTS.md e analise a estrutura atual do PromoBot.

Quero implementar a Etapa [NÚMERO] — [NOME DA ETAPA].

OBJETIVO
[Descrever o objetivo.]

CONTEXTO
Considere a arquitetura existente e preserve as funcionalidades que já funcionam.

REQUISITOS
[Inserir os requisitos específicos da etapa.]

CRITÉRIOS DE ACEITE
[Inserir os critérios de conclusão.]

REGRAS
- Não modificar funcionalidades não relacionadas sem necessidade.
- Não utilizar mocks em funcionalidades de produção.
- Implementar tratamento de erros.
- Criar testes automatizados.
- Manter compatibilidade com as etapas anteriores.
- Documentar decisões arquiteturais.
- Utilizar integrações oficiais.
- Não inventar endpoints ou permissões.

EXECUÇÃO
Primeiro, analise o código e apresente um plano de implementação.
Depois, implemente a etapa, execute os testes e corrija os problemas encontrados.

Ao finalizar, apresente:
1. Arquivos criados.
2. Arquivos modificados.
3. Funcionalidades concluídas.
4. Testes executados e resultados.
5. Configurações necessárias.
6. Pendências e limitações.
7. Próximo passo recomendado.

Não avance para a próxima etapa sem concluir e validar a atual.
```

------------------------------------------------------------------------

# 6. Ordem de execução

    Ordem Etapa               Entrega principal
  ------- ------------------- -----------------------------
        0 Auditoria           Diagnóstico do projeto
        1 Arquitetura         Estrutura modular
        2 Banco de dados      Persistência e migrations
        3 Marketplaces        Coletores integrados
        4 Motor inteligente   Seleção de ofertas
        5 Conteúdo            Textos e imagens
        6 Distribuição        Publicação multicanal
        7 Agendador           Automação inteligente
        8 Dashboard           Painel administrativo
        9 Produção            Deploy e monitoramento
       10 Analytics           Otimização baseada em dados

## 7. Orientações para o desenvolvimento

-   Não tentar implementar todas as etapas em uma única solicitação.
-   Não desenvolver o dashboard antes de estabilizar os contratos da
    API.
-   Não considerar uma integração pronta apenas porque o código foi
    escrito.
-   Validar credenciais e permissões reais antes de planejar a operação
    de cada marketplace.
-   Manter testes automatizados e documentação atualizados.
-   Fazer commits pequenos e identificáveis ao concluir etapas.
-   Não publicar automaticamente ofertas que não passaram pelas
    validações.
-   Manter mecanismos de pausa global e pausa individual por canal.

## 8. Primeira solicitação recomendada

Depois de colocar este planejamento e o `AGENTS.md` no repositório,
iniciar o Codex com:

``` text
Leia o AGENTS.md e faça a Etapa 0 — Auditoria e preparação do PromoBot.

Analise o botNovo.py e todos os arquivos do projeto atual.

Não comece uma reescrita nem implemente as etapas seguintes.

Entregue:
1. Diagnóstico da arquitetura atual.
2. Funcionalidades que já funcionam.
3. Funcionalidades incompletas.
4. Problemas técnicos e de segurança.
5. Dependências e versões.
6. Integrações que exigem credenciais ou aprovação.
7. Plano de implementação incremental.

Se encontrar problemas críticos, explique-os e proponha a correção antes de alterar arquivos.
```

**Resultado esperado:** um projeto desenvolvido etapa por etapa, com
integrações verificadas, automação confiável e documentação suficiente
para manutenção e evolução.
