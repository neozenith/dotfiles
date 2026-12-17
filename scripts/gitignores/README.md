# Gitignores

Collection of fragments of common gitignores.

Having these snippets readily available as primitives allows building compositions.

Then I can assign aliases in [zsh/scripts/aliases_common.sh](zsh/scripts/aliases_common.sh).

The fragments are name `{fragment_name}.gi` so that `scripts/gitignores/*.gi` are all fragments.
We can then use shorthand like `common ai py` and it expands to:

```sh
scripts/gitignores/common.gi
scripts/gitignores/ai.gi
scripts/gitignores/py.gi
```

These `.gi` files are just text files we can `cat $GI_FILE >> .gitignore`.