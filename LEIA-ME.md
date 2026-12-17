# Ciclo em Campo: GitHub Pages + Azure Functions + Databricks

## O que esta no pacote
- `index.html`: frontend funcional novo (cadastro, listagem, edicao, exclusao, indicadores e login Microsoft). **Nao e a mesma interface do HTML original**.
- `index-original-referencia.html` e `estilos-original-referencia.css`: copia do seu layout anterior, preservado como referencia, NAO integrado.
- `function_app.py`: API HTTP Python para Azure Functions, protegida por token Microsoft Entra ID.
- `verificar_databricks.py`: teste local de conexão ao SQL Warehouse com autenticação interativa pelo navegador.
- `configuracao-backend.exemplo.json`: valores para configurar em Azure Function App > Settings > Environment variables (NAO publicar com segredos reais).

## Testar a conexao local com Databricks
1. Instale as dependencias: `python -m pip install -r requirements.txt`.
2. Execute `python verificar_databricks.py` em um terminal local; conclua o login quando o navegador abrir.
3. O script executa `SELECT 1 AS teste` no Warehouse configurado e imprime o status e o resultado.

## Configuracao
1. No Databricks, copie a URL da barra do navegador (host) e em SQL Warehouses > warehouse > Connection details copie o Warehouse ID (ou a sequencia apos /sql/1.0/warehouses/ no HTTP path).
2. Solicite ao administrador um Databricks service principal habilitado no workspace, com OAuth secret, acesso ao SQL Warehouse e privilegios USE CATALOG, USE SCHEMA, SELECT e MODIFY na tabela.
3. Solicite ao administrador Microsoft Entra duas App registrations: API (Expose an API com scope access_as_user) e frontend SPA com Redirect URI https://USUARIO.github.io/REPOSITORIO/ . Autorize o frontend a solicitar o escopo da API.
4. Crie Azure Function App (Python v2) e publique `function_app.py`, `host.json` e `requirements.txt` pelo VS Code/Azure Functions. Em Settings > Environment variables preencha as chaves do JSON de exemplo. Configure CORS com a origem exata https://USUARIO.github.io.
5. No `index.html`, preencha apenas API_URL, ENTRA_CLIENT_ID, ENTRA_TENANT_ID e API_SCOPE. Publique o `index.html` no GitHub Pages.
6. Em USER_GO_MAP_JSON, use os OIDs dos usuarios do Entra ID associados ao nome exato do GO. Em MANAGER_OIDS, liste os OIDs dos gestores. Isso e demonstrativo; para producao, prefira grupos/roles corporativos geridos centralmente.

## Observacoes importantes
- NUNCA publique client secret ou token Databricks no GitHub. O arquivo de exemplo nao deve receber segredos reais.
- A tabela deve ter `horario_inicio` e `horario_fim` STRING (HH:MM). Se forem TIMESTAMP, adapte conversao SQL/API antes de usar.
- O IDENTITY deve permitir escrita; confirme a sintaxe e permissoes da tabela no seu workspace.
- Limite de 500 registros nesta versao. Para volume maior, implemente paginacao e leitura de chunks.
- `index.html` novo nao reproduz o dashboard e calendario do arquivo original. A API esta pronta para ser ligada a ele posteriormente.
- Login e acesso exigem configuracao real do Entra ID, Azure e Databricks; nenhum acesso real foi testado.
- Recomendado revisar com TI corporativa antes de publicar em GitHub Pages, que e publicamente acessivel.
