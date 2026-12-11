# Gerador de carga empacotado, para rodar dentro da rede do Docker (sem passar
# pela porta publicada do host). Requer o jar gerado por: mvn -q -DskipTests package
FROM eclipse-temurin:21-jre
WORKDIR /app
COPY target/iotpg.jar /app/iotpg.jar
ENTRYPOINT ["java", "-jar", "/app/iotpg.jar"]
