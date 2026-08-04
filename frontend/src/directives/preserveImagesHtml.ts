import type { Directive } from "vue";

const renderedHtml = new WeakMap<HTMLElement, string>();

function syncAttributes(element: HTMLElement, nextElement: HTMLElement) {
  const nextNames = new Set(Array.from(nextElement.attributes, (attribute) => attribute.name));
  for (const attribute of Array.from(element.attributes)) {
    if (!nextNames.has(attribute.name)) {
      element.removeAttribute(attribute.name);
    }
  }
  for (const attribute of Array.from(nextElement.attributes)) {
    if (element.getAttribute(attribute.name) !== attribute.value) {
      element.setAttribute(attribute.name, attribute.value);
    }
  }
}

function canPatchNode(current: Node, next: Node): boolean {
  if (current.nodeType !== next.nodeType) return false;
  if (current.nodeType !== Node.ELEMENT_NODE) return true;
  return (current as Element).tagName === (next as Element).tagName;
}

function patchNode(current: Node, next: Node) {
  if (current.nodeType === Node.TEXT_NODE || current.nodeType === Node.COMMENT_NODE) {
    if (current.nodeValue !== next.nodeValue) current.nodeValue = next.nodeValue;
    return;
  }

  const currentElement = current as HTMLElement;
  const nextElement = next as HTMLElement;
  if (
    currentElement.tagName === "IMG"
    && currentElement.getAttribute("src") === nextElement.getAttribute("src")
  ) {
    syncAttributes(currentElement, nextElement);
    return;
  }

  syncAttributes(currentElement, nextElement);
  patchChildren(currentElement, nextElement);
}

function patchChildren(currentParent: Node, nextParent: Node) {
  const nextChildren = Array.from(nextParent.childNodes);
  for (let index = 0; index < nextChildren.length; index += 1) {
    const nextChild = nextChildren[index];
    const currentChild = currentParent.childNodes[index];
    if (!currentChild) {
      currentParent.appendChild(nextChild.cloneNode(true));
      continue;
    }
    if (!canPatchNode(currentChild, nextChild)) {
      currentParent.replaceChild(nextChild.cloneNode(true), currentChild);
      continue;
    }
    patchNode(currentChild, nextChild);
  }

  while (currentParent.childNodes.length > nextChildren.length) {
    currentParent.lastChild?.remove();
  }
}

function updateHtmlPreservingImages(element: HTMLElement, html: string) {
  if (renderedHtml.get(element) === html) return;

  const template = document.createElement("template");
  template.innerHTML = html;
  patchChildren(element, template.content);
  renderedHtml.set(element, html);
}

export const preserveImagesHtml: Directive<HTMLElement, string> = {
  mounted(element, binding) {
    updateHtmlPreservingImages(element, binding.value || "");
  },
  updated(element, binding) {
    updateHtmlPreservingImages(element, binding.value || "");
  },
};
