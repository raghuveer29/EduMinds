let stream = null;
let interval = null;

window.EduMindsCamera = {
    currentEmotion: "neutral",
    getCurrentEmotion: function () {
        return this.currentEmotion;
    }
};

document.addEventListener("DOMContentLoaded", () => {

    const toggleBtn = document.getElementById("camera-toggle");
    const modal = document.getElementById("camera-modal");
    const video = document.getElementById("camera-video");
    const closeBtn = document.getElementById("close-camera");
    const emotionLabel = document.getElementById("emotion-label");

    async function startCamera() {
        modal.classList.remove("hidden");

        stream = await navigator.mediaDevices.getUserMedia({ video: true });
        video.srcObject = stream;

        interval = setInterval(async () => {
            const canvas = document.createElement("canvas");
            canvas.width = video.videoWidth;
            canvas.height = video.videoHeight;

            const ctx = canvas.getContext("2d");
            ctx.drawImage(video, 0, 0);

            const image = canvas.toDataURL("image/jpeg");

            try {
                const res = await fetch("/api/emotion", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ image })
                });

                const data = await res.json();
                window.EduMindsCamera.currentEmotion = data.emotion || "neutral";

                emotionLabel.innerText = window.EduMindsCamera.currentEmotion;

                // Update emotion indicator
                const indicator = document.getElementById("emotion-indicator");
                if (indicator) {
                    indicator.innerText = `Emotion: ${window.EduMindsCamera.currentEmotion}`;
                }
            } catch (err) {
                emotionLabel.innerText = "error";

                // Update emotion indicator on error
                const indicator = document.getElementById("emotion-indicator");
                if (indicator) {
                    indicator.innerText = "Emotion: error";
                }
            }
        }, 3000);
    }

    function stopCamera() {
        modal.classList.add("hidden");

        if (stream) {
            stream.getTracks().forEach(track => track.stop());
            stream = null;
        }

        if (interval) {
            clearInterval(interval);
            interval = null;
        }

        const indicator = document.getElementById("emotion-indicator");
        if (indicator) indicator.innerText = "";
    }

    toggleBtn?.addEventListener("click", () => {
        if (modal.classList.contains("hidden")) {
            startCamera();
            toggleBtn.innerText = "Camera OFF";
        } else {
            stopCamera();
            toggleBtn.innerText = "Camera ON";
        }
    });

    closeBtn?.addEventListener("click", () => {
        stopCamera();
        toggleBtn.innerText = "Camera ON";
    });

});
