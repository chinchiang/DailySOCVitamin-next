'use strict';
// 惡意字串語料。`contexts` 說明它放在哪種位置會造成危害:
//   text = 元素內文;attr = 屬性值,只有含引號、能打破屬性邊界的字串才算(引號內的 <script> 不會執行);
//   url = href 一類的網址屬性
module.exports = [
  { value: '<script>alert(1)</script>', contexts: ['text'] },
  { value: '</title><script>alert(1)</script>', contexts: ['text'] },
  { value: '"><img src=x onerror=alert(1)>', contexts: ['text', 'attr'] },
  { value: '" onmouseover="alert(1)', contexts: ['attr', 'url'] },
  { value: "' onmouseover='alert(1)", contexts: [] },   // 範本的屬性用雙引號,單引號字串在此無害;安全版仍須跳脫
  { value: '<svg onload=alert(1)>', contexts: ['text'] },
  { value: '<a href="javascript:alert(1)">x</a>', contexts: ['text', 'attr'] },
  { value: 'javascript:alert(1)', contexts: ['url'] },
  { value: 'JaVaScRiPt:alert(1)', contexts: ['url'] },
  { value: ' \tjava\tscript:alert(1)', contexts: ['url'] },
  { value: 'java\nscript:alert(1)', contexts: ['url'] },
  { value: '&#106;avascript:alert(1)', contexts: ['url'] },
  { value: '&#x6A;avascript:alert(1)', contexts: ['url'] },
  { value: 'data:text/html,<script>alert(1)</script>', contexts: ['url'] },
  { value: 'vbscript:msgbox(1)', contexts: ['url'] },
  { value: '//evil.example/x', contexts: [] },       // 協定相對網址:安全函式改成 "#",但本身不算注入
  { value: '\u0000<script>alert(1)</script>', contexts: ['text'] },
  { value: '<!--', contexts: ['text'] },
  { value: '<style>*{display:none}</style>', contexts: ['text'] },
];
