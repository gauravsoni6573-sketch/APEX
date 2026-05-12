import os, re, webbrowser

jsx_path = r'd:\Downloads\ai_learning_ui.jsx'

with open(jsx_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Remove imports
content = re.sub(r'import\s+.*?from\s+[\'"].*?[\'"];?', '', content, flags=re.DOTALL)

# Add hooks
hooks = 'const { useState, useEffect, useRef } = React;\n\n'

# Remove export default
content = content.replace('export default function App', 'function App')

# Add render logic
script_content = hooks + content + '\n\nconst root = ReactDOM.createRoot(document.getElementById("root"));\nroot.render(<App />);'

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>AI Learning UI Preview</title>
    <script crossorigin src="https://unpkg.com/react@18/umd/react.development.js"></script>
    <script crossorigin src="https://unpkg.com/react-dom@18/umd/react-dom.development.js"></script>
    <script src="https://unpkg.com/@babel/standalone/babel.min.js"></script>
    <style>
        body, html {{ margin: 0; padding: 0; height: 100%; }}
        #root {{ height: 100%; }}
    </style>
</head>
<body>
    <div id="root"></div>
    <script type="text/babel">
{script_content}
    </script>
</body>
</html>"""

html_path = os.path.abspath('temp_ui_preview.html')
with open(html_path, 'w', encoding='utf-8') as f:
    f.write(html)

print(f"Created HTML at: {html_path}")
webbrowser.open('file://' + html_path.replace('\\', '/'))
print("Opened in browser.")
