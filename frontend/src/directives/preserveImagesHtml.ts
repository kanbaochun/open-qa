import type { Directive } from "vue";

const renderedHtml = new WeakMap<HTMLElement, string>();

function imageKey(image: HTMLImageElement): string {
  return image.getAttribute("src") || "";
}

function updateHtmlPreservingImages(element: HTMLElement, html: string) {
  if (renderedHtml.get(element) === html) return;

  const existingImages = new Map<string, HTMLImageElement[]>();
  element.querySelectorAll<HTMLImageElement>("img[src]").forEach((image) => {
    const key = imageKey(image);
    if (!key) return;
    const images = existingImages.get(key) || [];
    images.push(image);
    existingImages.set(key, images);
  });

  const template = document.createElement("template");
  template.innerHTML = html;
  template.content.querySelectorAll<HTMLImageElement>("img[src]").forEach((nextImage) => {
    const key = imageKey(nextImage);
    const matches = existingImages.get(key);
    const existingImage = matches?.shift();
    if (!existingImage) return;

    for (const attribute of Array.from(nextImage.attributes)) {
      if (attribute.name !== "src") {
        existingImage.setAttribute(attribute.name, attribute.value);
      }
    }
    nextImage.replaceWith(existingImage);
  });

  element.replaceChildren(template.content);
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
