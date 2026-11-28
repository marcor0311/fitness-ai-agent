type Attributes = Record<string, string | number | boolean | ((event: never) => void) | null | undefined>;
type Child = Node | string | number | boolean | null | undefined;

export function element<Tag extends keyof HTMLElementTagNameMap>(tag: Tag, attrs: Attributes = {},
  ...children: (Child | Child[])[]): HTMLElementTagNameMap[Tag] {
  const node = document.createElement(tag);
  let value: string | undefined;
  for (const [key, current] of Object.entries(attrs)) {
    if (current == null || current === false) continue;
    if (key.startsWith('on') && typeof current === 'function') {
      node.addEventListener(key.slice(2), current as EventListener);
    } else if (key === 'value') {
      value = String(current);
    } else if (key === 'checked' && node instanceof HTMLInputElement) {
      node.checked = Boolean(current);
    } else {
      node.setAttribute(key, current === true ? '' : String(current));
    }
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    node.append(child instanceof Node ? child : String(child));
  }
  if (value !== undefined && 'value' in node) node.value = value;
  return node;
}

export function requiredElement<ElementType extends HTMLElement>(root: HTMLElement, selector: string) {
  const element = root.querySelector<ElementType>(selector);
  if (!element) throw new Error(`Falta el elemento ${selector}.`);
  return element;
}
