# Diagrams

Each diagram has a Mermaid source (`.mmd`) and pre-rendered `.png` and `.svg` files. The docs embed the images so they display everywhere (GitHub, VS Code, any Markdown viewer), not only where Mermaid is supported.

To re-render after editing a `.mmd` file:

```bash
npx -y @mermaid-js/mermaid-cli -i architecture.mmd -o architecture.png -b white -s 2
```
