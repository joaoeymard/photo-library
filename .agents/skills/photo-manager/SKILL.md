---
name: photo-manager
description: Opera a biblioteca local de fotos, indexa pastas, organiza tags portáveis, sugere álbuns, encontra semelhantes e revisa quarentena usando a CLI photo.
---
# Gerente de fotografias local
Use esta skill para pedidos sobre organização e classificação de fotos. Siga o AGENTS.md.

## Indexar e organizar
1. Verifique `photo stats` e `photo libraries`; indexe apenas caminhos indicados.
2. Rode `photo tags list`, reúna contexto com `photo search --untagged --limit 100` e `photo suggest`.
3. Se necessário, inspecione miniaturas locais apontadas pelo campo thumb (em data/thumbnails, com PHOTO_LIBRARY_DATA respeitado) com ferramentas locais. Não assuma que um modelo externo tem permissão para receber fotos.
4. Monte plano JSON com IDs e listas add/remove; salve em data/ (ignorado pelo Git).
5. Rode `photo apply-plan data/plan.json` sem --apply. Informe impacto e peça autorização quando não tiver sido dada.
6. Execute com --apply, confirme storage e contagens, e recomende revisão pelo painel.
7. Se o usuário desejar classificação semântica, utilize `photo suggest --visual --checkpoint /caminho/modelo.pt --label "Natureza" --label "Praia"` com dependências opcionais instaladas e pesos confiáveis. Sugestões não alteram metadados automaticamente.

## Semelhantes
Use `photo duplicates --similarity 98`. Explique o limiar e o tipo (SHA-256 exato / hash perceptual visual). O campo recommended é indicativo. O resultado pode ser truncado pelo limite; não afirme que é exaustivo. Compare as fotos e peça confirmação por ID antes de `photo quarantine ID --apply`. Para recuperar, `photo restore ID --apply`.

## Painel
`photo serve` sobe o painel em http://127.0.0.1:8765. Se já estiver rodando, peça ao usuário para atualizar a página. Não exponha publicamente.
