const gpsButton = document.getElementById("gpsButton");

const latitudeInput = document.getElementById("latitude");
const longitudeInput = document.getElementById("longitude");

const map = L.map("map").setView([17.3850, 78.4867], 12);

L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors"
}).addTo(map);

let marker = null;

function showLocation(latitude, longitude) {

    latitudeInput.value = latitude;
    longitudeInput.value = longitude;

    map.setView([latitude, longitude], 15);

    if (marker) {
        map.removeLayer(marker);
    }

    marker = L.marker([latitude, longitude])
        .addTo(map)
        .bindPopup("Your selected emergency location")
        .openPopup();
}

gpsButton.addEventListener("click", function () {

    if (!navigator.geolocation) {
        alert("GPS is not supported by this browser.");
        return;
    }

    gpsButton.textContent = "Getting location...";

    navigator.geolocation.getCurrentPosition(

        function (position) {

            showLocation(
                position.coords.latitude,
                position.coords.longitude
            );

            gpsButton.textContent = "Location Found";
        },

        function () {

            alert("Unable to get GPS location. Allow location access or enter coordinates manually.");

            gpsButton.textContent = "Get My Current Location";
        },

        {
            enableHighAccuracy: true,
            timeout: 15000
        }

    );

});