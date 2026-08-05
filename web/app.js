
import { Editor } from 'bytemd';
import gfm from '@bytemd/plugin-gfm';
import highlight from '@bytemd/plugin-highlight';
import zhHans from 'bytemd/locales/zh_Hans.json';
import 'bytemd/dist/index.css';
import 'highlight.js/styles/github.css';
import './style.css';

const files = document.querySelector('#files');
const crumbs = document.querySelector('#crumbs');
const markdownHost = document.querySelector('#markdown-editor');
const textEditor = document.querySelector('#text-editor');
const filename = document.querySelector('#filename');
const save = document.querySelector('#save');
const status = document.querySelector('#status');
const themeButton = document.querySelector('#editor-theme');
let current = '', dirty = false, markdown = false, markdownEditor, markdownValue = '';
let editorDark = localStorage.getItem('editor-theme') === 'dark' ||
    !localStorage.getItem('editor-theme') && matchMedia('(prefers-color-scheme: dark)').matches;

function applyEditorTheme() {
    document.documentElement.dataset.editorTheme = editorDark ? 'dark' : 'light';
    themeButton.textContent = editorDark ? '☀️ 浅色编辑器' : '🌙 暗色编辑器';
    themeButton.setAttribute('aria-pressed', String(editorDark));
    themeButton.title = editorDark ? '切换到浅色编辑器' : '切换到暗色编辑器';
}

themeButton.onclick = () => {
    editorDark = !editorDark;
    localStorage.setItem('editor-theme', editorDark ? 'dark' : 'light');
    applyEditorTheme();
};

applyEditorTheme();

function setMarkdownValue(value) {
    markdownValue = value;
    if (!markdownEditor) {
        markdownEditor = new Editor({
            target: markdownHost,
            props: {
                value,
                plugins: [gfm(), highlight()],
                locale: zhHans,
                mode: 'auto',
                placeholder: '开始编写 Markdown…'
            }
        });
        markdownEditor.$on('change', event => {
            markdownValue = event.detail.value;
            markdownEditor.$set({ value: markdownValue });
            markDirty();
        });
    } else {
        markdownEditor.$set({ value });
    }
}

async function request(url, options) {
    const response = await fetch(url, options);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || '请求失败');
    return data;
}

async function browse(path) {
    try {
        const data = await request('/api/files?path=' + encodeURIComponent(path));
        crumbs.textContent = '📁 /' + path; files.innerHTML = '';
        if (path) addEntry('↩ 上级目录', 'dir', () => browse(path.split('/').slice(0, -1).join('/')));
        data.forEach(item => addEntry((item.type === 'directory' ? '📁 ' : '📄 ') + item.name, item.type === 'directory' ? 'dir' : '', () => item.type === 'directory' ? browse(item.path) : openFile(item.path), item.type === 'file' ? size(item.size) : ''));
    }
    catch (e) { status.textContent = e.message; }
}

function addEntry(label, cls, click, meta = '') {
    const div = document.createElement('div'); div.className = 'entry ' + cls; div.textContent = label;
    const small = document.createElement('small'); small.textContent = meta; div.appendChild(small); div.onclick = click; files.appendChild(div);
}

async function openFile(path) {
    if (dirty && !confirm('当前修改尚未保存，确定离开吗？')) return;
    try {
        const data = await request('/api/file?path=' + encodeURIComponent(path));
        current = path; markdown = /\.(md|markdown|mdown|mkd)$/i.test(path);
        markdownHost.hidden = !markdown; textEditor.hidden = markdown;
        if (markdown) {
            setMarkdownValue(data.content);
        } else {
            textEditor.value = data.content; textEditor.disabled = false;
        }
        save.disabled = false; dirty = false;
        filename.textContent = path; status.textContent = '已打开';
    } catch (e) { status.textContent = e.message; }
}

async function saveFile() {
    if (!current) return;
    status.textContent = '保存中…';
    try {
        await request('/api/file?path=' + encodeURIComponent(current),
            {
                method: 'PUT', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ content: markdown ? markdownValue : textEditor.value })
            });

        dirty = false; status.textContent = '已保存';
    } catch (e) { status.textContent = e.message; }
}

function size(n) { return n < 1024 ? n + ' B' : (n / 1024).toFixed(1) + ' KB'; }

function markDirty() {
    if (!current) return;
    dirty = true; status.textContent = '未保存';
}

textEditor.addEventListener('input', markDirty);
save.onclick = saveFile; crumbs.onclick = () => browse('');
document.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); saveFile(); } });
window.addEventListener('beforeunload', e => { if (dirty) { e.preventDefault(); e.returnValue = ''; } });

browse('');
