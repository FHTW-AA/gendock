// Health check for the HAPI FHIR container.
//
// hapiproject/hapi is a distroless image: it has a Java runtime but no shell,
// curl or wget, so the compose health check runs this class with `java`.
// Exits 0 when the URL answers HTTP 200, 1 otherwise.
//
// The compiled HealthCheck.class sits next to this file. To rebuild it:
//   docker run --rm -v "$PWD/deploy/healthcheck:/src" -w /src \
//     eclipse-temurin:17-jdk javac --release 17 HealthCheck.java

import java.net.HttpURLConnection;
import java.net.URL;

public class HealthCheck {
    public static void main(String[] args) {
        String target = args.length > 0 ? args[0] : "http://localhost:8080/fhir/metadata";
        try {
            HttpURLConnection conn = (HttpURLConnection) new URL(target).openConnection();
            conn.setConnectTimeout(3000);
            conn.setReadTimeout(4000);
            int status = conn.getResponseCode();
            conn.disconnect();
            System.exit(status == 200 ? 0 : 1);
        } catch (Exception e) {
            System.err.println("health check failed: " + e);
            System.exit(1);
        }
    }
}
