async function refreshHospitalCases() {

    const message = document.getElementById("refreshMessage");

    try {

        const response = await fetch("/api/hospital/cases");

        if (!response.ok) {
            throw new Error("Could not refresh cases.");
        }

        const cases = await response.json();

        message.textContent =
            `Last refreshed: ${new Date().toLocaleTimeString()} | Assigned cases: ${cases.length}`;

    } catch (error) {

        message.textContent = "Unable to refresh hospital information.";

    }

}

refreshHospitalCases();

setInterval(refreshHospitalCases, 15000);