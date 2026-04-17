# Documentation Index

This directory contains comprehensive technical documentation for the YouTube Q&A Chatbot system.

## Architecture Documentation

### [ARCHITECTURE_DIAGRAMS.md](./ARCHITECTURE_DIAGRAMS.md) ⭐ **Start Here**
High-level architecture diagrams using **Mermaid** notation:
- System component diagram
- Data flow diagrams
- Sequence diagrams
- Tech stack overview
- Deployment view

**Best viewed in:** GitHub, VS Code (with Mermaid extension), Notion, or any Markdown viewer with Mermaid support.

### [ARCHITECTURE_ASCII.md](./ARCHITECTURE_ASCII.md)
Comprehensive ASCII architecture diagrams:
- Layer-by-layer breakdown
- Data flow visualization
- Port configuration
- Technology stack details
- Security & scaling considerations

**Best viewed in:** Any text editor, terminal, or Markdown viewer.

### [SSE_STREAMING_ARCHITECTURE.md](./SSE_STREAMING_ARCHITECTURE.md)
Detailed technical documentation on Server-Sent Events implementation:
- Frontend SSE handling
- Backend streaming endpoint
- Event buffering and parsing
- Error handling strategies
- Line-splitting issues and solutions

**Best for:** Understanding how real-time streaming works in this application.

## Quick Navigation

### For System Understanding
1. **ARCHITECTURE_DIAGRAMS.md** - Visual overview of system components
2. **ARCHITECTURE_ASCII.md** - Detailed technical breakdown

### For Development
1. **SSE_STREAMING_ARCHITECTURE.md** - Streaming implementation details
2. **../BUGFIX_SUMMARY.md** - Bug fix documentation
3. **../TROUBLESHOOTING.md** - Common issues and solutions

### For Deployment
1. **ARCHITECTURE_ASCII.md** - Infrastructure and scaling info
2. **../README.md** - Setup instructions
3. **../SETUP_GUIDE.md** - Quick start guide

## Diagram Types

| Diagram Type | Format | Best For |
|-------------|--------|----------|
| Component Diagram | Mermaid | System structure |
| Sequence Diagram | Mermaid | Data flow |
| Mind Map | Mermaid | Feature overview |
| Infrastructure | ASCII | Network topology |
| Data Flow | ASCII | Detailed processing |

## Viewing Tips

### Mermaid Diagrams
- **GitHub**: Rendered automatically in Markdown
- **VS Code**: Install "Markdown Preview Mermaid Support" extension
- **Local**: Use [Mermaid Live Editor](https://mermaid.live/)

### ASCII Diagrams
- Terminal: `cat docs/ARCHITECTURE_ASCII.md`
- VS Code: Best viewed with word wrap disabled
- GUI editors: Scroll horizontally to see full diagrams

## Contributing

When updating architecture, please update:
1. The relevant diagram file
2. This index
3. The main README if adding major components

---
For questions or clarifications, refer to the specific diagram files or check TROUBLESHOOTING.md for operational guidance.
