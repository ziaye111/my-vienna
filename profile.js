"use strict";
for (const form of document.querySelectorAll("form.photo-upload")) {
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const status = form.querySelector("[role=status]");
    const button = form.querySelector("button");
    const file = form.querySelector("input[type=file]").files[0];
    if (!file || file.size > 8 * 1024 * 1024 ||
        !["image/jpeg","image/png","image/webp"].includes(file.type)) {
      status.textContent = "Choose a JPEG, PNG, or WebP file under 8 MB.";
      return;
    }
    button.disabled = true;
    try {
      const bitmap = await createImageBitmap(file);
      if (bitmap.width * bitmap.height > 32000000) {
        bitmap.close();
        throw new Error("Choose an image under 32 megapixels.");
      }
      const ratio = Math.min(1, 640 / Math.max(bitmap.width, bitmap.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(bitmap.width * ratio));
      canvas.height = Math.max(1, Math.round(bitmap.height * ratio));
      const ctx = canvas.getContext("2d");
      ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      bitmap.close();
      const rgba = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
      const body = new Uint8Array(8 + rgba.length);
      const header = new DataView(body.buffer);
      header.setUint32(0, canvas.width);
      header.setUint32(4, canvas.height);
      body.set(rgba, 8);
      const response = await fetch(form.dataset.upload, {
        method: "POST",
        headers: {"Content-Type": "application/octet-stream", "X-Form-Token": form.dataset.token},
        body,
        redirect: "error"
      });
      if (!response.ok) throw new Error("The photo could not be saved. Check that the draft is still editable.");
      // Refresh only the matching preview so unsaved address fields are not lost.
      const card = form.closest(".card");
      let preview = card.querySelector("img");
      if (!preview) {
        preview = document.createElement("img");
        preview.className = "draft-photo";
        preview.alt = card.querySelector("h3").textContent;
        card.insertBefore(preview, form);
      }
      preview.src = form.dataset.upload + "?v=" + Date.now();
      status.textContent = "Photo saved. Reload the page if you want to remove it.";
    } catch (error) {
      status.textContent = error.message || "Try a different photo.";
    } finally {
      button.disabled = false;
    }
  });
}
