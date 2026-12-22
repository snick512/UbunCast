// Deliberately unsafe scanner fixtures, never shipped as application assets.
function unsafeCode(text) {
  // ruleid: ubuncast-javascript-dynamic-code
  eval(text);
  // ruleid: ubuncast-javascript-dynamic-code
  new Function(text);
  // ruleid: ubuncast-javascript-dynamic-code
  setTimeout("doWork()", 100);
  // ok: ubuncast-javascript-dynamic-code
  setTimeout(() => doWork(), 100);
  // ruleid: ubuncast-javascript-document-write
  document.write(text);
}

function unsafeURL(element) {
  const value = location.hash;
  // ruleid: ubuncast-javascript-url-to-html
  element.innerHTML = value;
}

function safeURL(element) {
  // ok: ubuncast-javascript-url-to-html
  element.textContent = location.search;
}
