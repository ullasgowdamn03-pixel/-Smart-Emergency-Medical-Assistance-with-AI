const trackingMapElement = document.getElementById("trackingMap");
const emergencyId = Number(trackingMapElement.dataset.emergencyId);

const trackingMap = L.map("trackingMap").setView(
    [17.3850, 78.4867],
    13
);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors"
}).addTo(trackingMap);

let emergencyMarker = null;
let ambulanceMarker = null;
let hospitalMarker = null;

async function updateTracking() {

    try {

        const response = await fetch(`/api/tracking/${emergencyId}`);

        if (!response.ok) {
            throw new Error("Unable to retrieve tracking information.");
        }

        const data = await response.json();

        document.getElementById("status").textContent = data.status;

        document.getElementById("ambulance").textContent =
            data.ambulance_name || "Not assigned";

        document.getElementById("hospital").textContent =
            data.hospital_name || "Not assigned";

        const emergencyPosition = [
            data.latitude,
            data.longitude
        ];

        if (!emergencyMarker) {

            emergencyMarker = L.marker(emergencyPosition)
                .addTo(trackingMap)
                .bindPopup("Emergency location");

        } else {

            emergencyMarker.setLatLng(emergencyPosition);

        }

        const points = [emergencyPosition];

        if (data.ambulance_latitude !== null &&
            data.ambulance_latitude !== undefined) {

            const ambulancePosition = [
                data.ambulance_latitude,
                data.ambulance_longitude
            ];

            if (!ambulanceMarker) {

                ambulanceMarker = L.marker(ambulancePosition)
                    .addTo(trackingMap)
                    .bindPopup("Demo ambulance location");

            } else {

                ambulanceMarker.setLatLng(ambulancePosition);

            }

            points.push(ambulancePosition);
        }

        if (data.hospital_latitude !== null &&
            data.hospital_latitude !== undefined) {

            const hospitalPosition = [
                data.hospital_latitude,
                data.hospital_longitude
            ];

            if (!hospitalMarker) {

                hospitalMarker = L.marker(hospitalPosition)
                    .addTo(trackingMap)
                    .bindPopup("Demo hospital location");

            } else {

                hospitalMarker.setLatLng(hospitalPosition);

            }

            points.push(hospitalPosition);
        }

        trackingMap.fitBounds(points, {
            padding: [40, 40],
            maxZoom: 15
        });

    } catch (error) {

        console.error(error);

    }

}

updateTracking();

setInterval(updateTracking, 10000);