# ADR-0011 — Contract-first enterprise ticket API

- **Date:** 2026-12-09
- **Status:** Implemented and verified for synthetic loopback use.

## Context

The Java enterprise API needs a small read endpoint that the Python AI service can exercise across an HTTP boundary. Java owns ticket authorization. The initial caller and ticket data are synthetic fixtures.

## Toolchain decision

| Component | Selection and basis |
|---|---|
| Java | Compile with `--release 25`. Select Eclipse Temurin `25.0.5.1+2` as the reference JDK for repeatable builds. Java 25 is an LTS release, and this is the current Temurin 25 build at verification. [Temurin support roadmap](https://adoptium.net/support/) · [Temurin release](https://github.com/adoptium/temurin25-binaries/releases/tag/jdk-25.0.5.1%2B2) |
| Spring Boot | Use stable `4.2.0` with Spring MVC, Boot-managed dependencies, and Jackson 3. Spring documents Java 17 through 27 and Maven 3.6.3 or later for this release. [Release announcement](https://spring.io/blog/2026/11/19/spring-boot-4-2-0-available-now/) · [System requirements](https://docs.spring.io/spring-boot/4.2/system-requirements.html) · [JSON support](https://docs.spring.io/spring-boot/4.2/reference/features/json.html) |
| Maven | Use Maven `3.10.2` via Maven Wrapper `3.3.4` in `only-script` mode. Pin and verify the Maven distribution checksum and set `project.build.outputTimestamp`. Compare executable JAR hashes from two clean builds on the same recorded JDK. [Maven releases](https://maven.apache.org/docs/history.html) · [Wrapper release](https://maven.apache.org/tools/wrapper/download.cgi) · [Wrapper configuration](https://maven.apache.org/tools/wrapper/) · [Reproducible builds](https://maven.apache.org/guides/mini/guide-reproducible-builds.html) |
| OpenAPI | Use OpenAPI `3.0.4` for the YAML and OpenAPI Generator `7.28.0` for Maven generation. The 3.0 series covers every schema needed here and is supported by the selected generator. [OpenAPI specification](https://spec.openapis.org/oas/v3.0.4.html) · [Generator release](https://github.com/OpenAPITools/openapi-generator/releases/tag/v7.28.0) · [Maven plugin](https://openapi-generator.tech/docs/plugins/) |

## Design and trade-offs

The [OpenAPI YAML](../../services/enterprise-api/openapi/ticket-lookup.yaml) owns the HTTP contract. Maven runs the Spring generator during `generate-sources` and places the API interface and DTOs under `target/generated-sources/`. The handwritten controller implements the interface. Use the generator's Spring Boot 4 and Jackson 3 options and generate plain interfaces without default stub bodies. Disable runtime documentation generation and Swagger UI for this endpoint. Generation introduces a build step and makes changes to the HTTP contract visible during compilation. Handwriting the same interface and DTOs would simplify the build and require keeping those declarations in sync with the YAML. [Versioned Spring generator options](https://raw.githubusercontent.com/OpenAPITools/openapi-generator/v7.28.0/docs/generators/spring.md)

Use Java records for the tenant-qualified lookup key and the fixture caller. The key gets value equality across both identifiers. The caller copies its permission set at construction. Keep these records within the handwritten lookup logic.

Use Jakarta Validation constraints from the generated method signature with Spring MVC's built-in method validation. Map `HandlerMethodValidationException` for the invalid path argument to the fixed API error through narrowly scoped controller advice. The lookup service checks fixture permissions for a valid ticket ID. [Spring MVC validation](https://docs.spring.io/spring-framework/reference/web/webmvc/mvc-controller/ann-validation.html)

## Trust boundary and expected responses

Enable the endpoint only with the explicit `synthetic` profile. Bind to `127.0.0.1` and fail startup before listening if the effective bind would expose the fixture endpoint on a wildcard or non-loopback address. Any local process that can reach the endpoint uses the same fixed caller. Java supplies the tenant and permitted IDs. The request supplies the ticket ID.

A permitted read returns `200` with `ticket_id` and `status`. Invalid ID syntax returns `400` with `{"code":"INVALID_TICKET_ID"}`. Forbidden, cross-tenant, and missing tickets all return `404` with `{"code":"TICKET_UNAVAILABLE"}`. The client maps only that status and documented body to an unavailable result. The Python HTTP client uses a fixed loopback destination, a deadline and a byte limit. It sends once, with redirects disabled, validates the response, and propagates caller cancellation.

## Verification

On 2026-12-09, Maven Wrapper selected Maven 3.10.2 and Temurin 25.0.5.1+2. The Spring generator parsed the YAML, and a clean compile produced the API interface and two DTOs with Java release 25. A subsequent offline compile passed from the local cache. The generated method carries the Jakarta `@Pattern` and `@Size` constraints, and generated DTOs use JSpecify nullability annotations.

On 2026-12-09, 11 Java tests passed offline. The startup tests verified that ordinary startup has no web server or fixture lookup. With the synthetic profile explicitly active, a test connected to Tomcat on IPv4 loopback. Startup rejected the synthetic fallback profile, IPv4 and IPv6 wildcard addresses, and a non-loopback address.

After the HTTP controller was added, all 17 Java tests passed offline. The MockMvc tests verified argument validation before lookup, exact success and error bodies, and that caller-supplied scope headers do not widen access. A separate Java loopback check exercised the same HTTP contract on real Tomcat.

The Python adapter uses the existing optional HTTPX pin. It sends a single GET to the fixed IPv4 loopback host and route with a trusted configurable port. A five-second default deadline and 1 KiB default response limit bound the exchange. Its direct transport ignores proxy environment variables and does not follow redirects. It checks JSON media type and identity encoding before streaming the body, rejects duplicate JSON keys, and validates a successful ticket against the shared Python contract and requested ID. Only the exact documented unavailable response returns `None`. The 388-test offline Python suite includes synthetic transport tests for these behaviors and response cleanup on timeout or caller cancellation.

With the reference toolchain, two clean builds passed all 17 Java tests and produced an executable JAR with the same SHA-256, `fbe6760191a55555ad7164f067585c061c1aea20bcd7c5784521fe45e1a0e051`. The Python client ran from a separate process and returned `OPEN` for `T-1042` and unavailable for `T-1043`, `T-2042`, and `T-9999`. The harness stopped the JAR child and confirmed that its loopback port closed.

From the repository root, set `JAVA_HOME` to a Java 25 JDK for the current shell, then build and run the fixture API with the following commands. The server uses `127.0.0.1:8080` by default.

```powershell
$cache = Join-Path (Get-Location).ProviderPath '.cache/enterprise-api'
$env:MAVEN_USER_HOME = Join-Path $cache 'maven-user'
$repository = Join-Path $cache 'repository'
.\services\enterprise-api\mvnw.cmd -f services/enterprise-api/pom.xml "-Dmaven.repo.local=$repository" -C clean verify
& "$env:JAVA_HOME/bin/java.exe" -jar services/enterprise-api/target/enterprise-api-0.1.0.jar --spring.profiles.active=synthetic
```
