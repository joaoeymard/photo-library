# Photo Library — instruções para Codex

O objetivo é organizar fotos reais sem mover, renomear ou duplicar os originais para criar álbuns. Uma foto pode pertencer a muitas tags. O navegador é o painel; o Codex é o operador, não um backend de IA em execução permanente.

## Antes de operar
1. Leia `README.md` e `.agents/skills/photo-manager/SKILL.md`.
2. Use `photo stats`, `photo libraries`, `photo tags list`.
3. Confirme quais diretórios o usuário autorizou. Não escaneie a raiz de um disco nem diretórios pessoais sem instrução.
4. Use o ambiente virtual do projeto. Todos os comandos abaixo também funcionam com `python -m photo_library.cli`.

## Regras inegociáveis
- Use somente a CLI para mutações do acervo; não escreva SQL nem modifique fotografias diretamente.
- Nunca envie imagens, metadados, nomes, caminhos ou miniaturas a serviços externos sem autorização específica. Não coloque essas informações no Git.
- Preserve o arquivo original: tags em XMP/IPTC incorporado quando ExifTool estiver disponível; sidecar XMP caso contrário. Não reencode imagens para alterar metadados.
- Não remova arquivos definitivamente. Use quarentena apenas após aprovação explícita dos IDs. Nunca automatize exclusão com base em score.
- Planos de tag devem passar por dry-run e revisão. Tags redundantes precisam ser mescladas com aprovação. Aproveite taxonomia existente.
- Não invente datas, pessoas ou lugares. Use EXIF, caminho, contexto fornecido e sugestões revisadas.
- Não confunda similaridade de hash com probabilidade de fotos serem iguais. Inspecione grupos e mostre a recomendação como heurística.
- Use modelos locais apenas com checkpoints confiáveis fornecidos pelo usuário. Não baixe pesos ou dependências de URLs aleatórias.
- Não exponha a API para a rede. O painel é destinado ao localhost.
- Registre resultados, erros e pendências; nunca declare concluída uma operação que falhou parcialmente.

## Fluxo do usuário
- Indexar: `photo scan --path "D:/Fotos"`
- Categorização: `photo suggest`, `photo suggestions`, revisar no painel.
- Para tags específicas, obtenha IDs com `photo search`; gere um plano JSON em `data/` e rode `photo apply-plan data/plan.json` (dry-run). Somente aplique com autorização.
- Para revisão visual: `photo duplicates --similarity 98`; abrir o painel, comparar, depois quarentena individual.
- Após operações, informe contagens, storage (embedded ou sidecar), erros e caminho do painel.
